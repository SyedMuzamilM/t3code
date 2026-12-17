// One terminal-initiated turn. Never create an audio recording on disk.
import AVFoundation
import Darwin
import Foundation
import Speech

func status(_ text: String) {
    FileHandle.standardError.write(Data((text + "\n").utf8))
}

func fail(_ text: String) -> Never {
    status(text)
    exit(1)
}

final class Turn {
    let engine = AVAudioEngine()
    let request = SFSpeechAudioBufferRecognitionRequest()
    let recognizer: SFSpeechRecognizer
    var task: SFSpeechRecognitionTask?
    var listening = false

    init() {
        guard let available = SFSpeechRecognizer(locale: Locale.current),
              available.supportsOnDeviceRecognition else {
            fail("On-device speech is not supported for this Mac and locale. Try --text.")
        }
        recognizer = available
        recognizer.queue = OperationQueue.main
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
    }

    func authorize() {
        SFSpeechRecognizer.requestAuthorization { permission in
            guard permission == .authorized else {
                fail("Speech Recognition permission is required for --mic.")
            }
            AVCaptureDevice.requestAccess(for: .audio) { granted in
                guard granted else { fail("Microphone permission denied.") }
                DispatchQueue.main.async { self.start() }
            }
        }
    }

    func start() {
        guard recognizer.isAvailable && recognizer.supportsOnDeviceRecognition else {
            fail("On-device speech unavailable. No cloud fallback.")
        }
        let mic = engine.inputNode
        let format = mic.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            fail("No active microphone input.")
        }
        mic.installTap(onBus: 0, bufferSize: 1024, format: format) { [request] buffer, _ in
            request.append(buffer)
        }
        task = recognizer.recognitionTask(with: request) { result, error in
            if let result = result, result.isFinal {
                self.stopListening()
                let text = result.bestTranscription.formattedString
                guard !text.isEmpty else { fail("No speech detected.") }
                FileHandle.standardOutput.write(Data(text.utf8))
                exit(0)
            }
            if error != nil {
                self.stopListening()
                fail("Could not transcribe locally. Check your offline speech resources.")
            }
        }
        engine.prepare()
        do {
            try engine.start()
        } catch {
            fail("Unable to start microphone.")
        }
        listening = true
        status("Listening on device (15 s max). Enter: finish. Ctrl+C: cancel.")
        DispatchQueue.global().async {
            let line = readLine()
            DispatchQueue.main.async {
                guard line != nil else { fail("Voice turn cancelled.") }
                self.stopListening()
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 15) { self.stopListening() }
    }

    func stopListening() {
        guard listening else { return }
        listening = false
        engine.stop()
        engine.inputNode.removeTap(onBus: 0)
        request.endAudio()
        status("Microphone off.")
        DispatchQueue.main.asyncAfter(deadline: .now() + 8) {
            self.task?.cancel()
            fail("Local transcription timed out.")
        }
    }
}

guard isatty(STDIN_FILENO) == 1 else { fail("Use an interactive terminal.") }
let turn = Turn()
turn.authorize()
dispatchMain()
