import Foundation
import CoreAudio
import AudioToolbox
import AVFoundation

// Capture stereo float32 PCM directly from a single macOS process (e.g. Ableton Live)
// via Apple's CoreAudio Process Tap API (macOS 14.2+).
//
// Usage: tap_capture <pid> <duration_seconds> <output_wav_path> [mute]
guard CommandLine.arguments.count >= 4,
      let targetPID = pid_t(CommandLine.arguments[1]),
      let duration = Double(CommandLine.arguments[2]) else {
    fputs("Usage: tap_capture <pid> <duration_seconds> <output.wav> [mute]\n", stderr)
    exit(2)
}
let outPath = CommandLine.arguments[3]
let muteOutput = CommandLine.arguments.count >= 5 && CommandLine.arguments[4] == "mute"

// 1. Translate PID to CoreAudio Process ObjectID
var pid = targetPID
var processObjectID: AudioObjectID = kAudioObjectUnknown
var propAddr = AudioObjectPropertyAddress(
    mSelector: kAudioHardwarePropertyTranslatePIDToProcessObject,
    mScope: kAudioObjectPropertyScopeGlobal,
    mElement: kAudioObjectPropertyElementMain
)
var dataSize = UInt32(MemoryLayout<AudioObjectID>.size)
var status = AudioObjectGetPropertyData(
    AudioObjectID(kAudioObjectSystemObject),
    &propAddr,
    UInt32(MemoryLayout<pid_t>.size),
    &pid,
    &dataSize,
    &processObjectID
)
guard status == noErr, processObjectID != kAudioObjectUnknown else {
    fputs("Failed to find CoreAudio process object for PID \(targetPID): OSStatus=\(status)\n", stderr)
    exit(1)
}

// 2. Create Process Tap Description (stereo mixdown of ONLY target process)
let tapDesc = CATapDescription(stereoMixdownOfProcesses: [processObjectID])
tapDesc.uuid = UUID()
tapDesc.muteBehavior = muteOutput ? .mutedWhenTapped : .unmuted
tapDesc.isPrivate = true
tapDesc.name = "AbletonLiveTap"

var tapID: AudioObjectID = kAudioObjectUnknown
status = AudioHardwareCreateProcessTap(tapDesc, &tapID)
guard status == noErr else {
    fputs("AudioHardwareCreateProcessTap failed: OSStatus=\(status)\n", stderr)
    exit(1)
}
defer { AudioHardwareDestroyProcessTap(tapID) }

// 3. Read tap stream format (ASBD)
var asbd = AudioStreamBasicDescription()
var asbdSize = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
var formatAddr = AudioObjectPropertyAddress(
    mSelector: kAudioTapPropertyFormat,
    mScope: kAudioObjectPropertyScopeGlobal,
    mElement: kAudioObjectPropertyElementMain
)
status = AudioObjectGetPropertyData(tapID, &formatAddr, 0, nil, &asbdSize, &asbd)
guard status == noErr else {
    fputs("Failed to read tap format: OSStatus=\(status)\n", stderr)
    exit(1)
}

// 4. Create private aggregate device wrapping the tap
let aggUID = "com.ableton-skill.tap-\(UUID().uuidString)"
let aggDict: [String: Any] = [
    kAudioAggregateDeviceNameKey as String: "AbletonTapAggregate",
    kAudioAggregateDeviceUIDKey as String: aggUID,
    kAudioAggregateDeviceIsPrivateKey as String: true,
    kAudioAggregateDeviceIsStackedKey as String: false,
    kAudioAggregateDeviceTapAutoStartKey as String: true,
    kAudioAggregateDeviceTapListKey as String: [
        [
            kAudioSubTapUIDKey as String: tapDesc.uuid.uuidString,
            kAudioSubTapDriftCompensationKey as String: true
        ]
    ]
]
var aggDeviceID: AudioObjectID = kAudioObjectUnknown
status = AudioHardwareCreateAggregateDevice(aggDict as CFDictionary, &aggDeviceID)
guard status == noErr else {
    fputs("AudioHardwareCreateAggregateDevice failed: OSStatus=\(status)\n", stderr)
    exit(1)
}
defer { AudioHardwareDestroyAggregateDevice(aggDeviceID) }

// 5. Open AVAudioFile matching the tap's exact format (interleaved float32)
guard let avFormat = AVAudioFormat(streamDescription: &asbd) else {
    fputs("Failed to create AVAudioFormat\n", stderr)
    exit(1)
}
let outURL = URL(fileURLWithPath: outPath)
try? FileManager.default.removeItem(at: outURL)
let audioFile = try AVAudioFile(
    forWriting: outURL,
    settings: avFormat.settings,
    commonFormat: avFormat.commonFormat,
    interleaved: avFormat.isInterleaved
)

var totalFrames: Int64 = 0
var peakAbs: Float = 0.0
let writeQueue = DispatchQueue(label: "tap.write")

var ioProcID: AudioDeviceIOProcID?
status = AudioDeviceCreateIOProcIDWithBlock(&ioProcID, aggDeviceID, writeQueue) { _, inInputData, _, _, _ in
    let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inInputData))
    guard let firstBuf = abl.first, firstBuf.mDataByteSize > 0 else { return }
    let bytesPerFrame = max(1, Int(asbd.mBytesPerFrame))
    let frameCount = AVAudioFrameCount(Int(firstBuf.mDataByteSize) / bytesPerFrame)
    guard frameCount > 0, let pcmBuf = AVAudioPCMBuffer(pcmFormat: avFormat, frameCapacity: frameCount) else { return }
    pcmBuf.frameLength = frameCount
    let dstABL = UnsafeMutableAudioBufferListPointer(pcmBuf.mutableAudioBufferList)
    for i in 0..<min(abl.count, dstABL.count) {
        if let src = abl[i].mData, let dst = dstABL[i].mData {
            let nBytes = Int(min(abl[i].mDataByteSize, dstABL[i].mDataByteSize))
            memcpy(dst, src, nBytes)
            let nFloats = nBytes / MemoryLayout<Float>.size
            let fptr = src.bindMemory(to: Float.self, capacity: nFloats)
            for j in 0..<nFloats {
                let a = abs(fptr[j])
                if a > peakAbs { peakAbs = a }
            }
        }
    }
    do {
        try audioFile.write(from: pcmBuf)
        totalFrames += Int64(frameCount)
    } catch {
        fputs("Write error: \(error)\n", stderr)
    }
}
guard status == noErr, let procID = ioProcID else {
    fputs("AudioDeviceCreateIOProcIDWithBlock failed: OSStatus=\(status)\n", stderr)
    exit(1)
}
defer { AudioDeviceDestroyIOProcID(aggDeviceID, procID) }

status = AudioDeviceStart(aggDeviceID, procID)
guard status == noErr else {
    fputs("AudioDeviceStart failed: OSStatus=\(status)\n", stderr)
    exit(1)
}

print("RECORDING_STARTED")
fflush(stdout)
Thread.sleep(forTimeInterval: duration)

AudioDeviceStop(aggDeviceID, procID)
writeQueue.sync {}
let db = peakAbs > 0 ? 20.0 * log10(Double(peakAbs)) : -Double.infinity
print(String(format: "RECORDING_DONE frames=%lld sample_rate=%.0f peak_dbfs=%.2f", totalFrames, asbd.mSampleRate, db))
