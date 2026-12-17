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
    exit(70)
}

func tag(_ locale: Locale) -> String {
    let identifier = locale.identifier.components(separatedBy: "@")[0]
    return Locale.canonicalLanguageIdentifier(from: identifier)
        .replacingOccurrences(of: "_", with: "-")
}

func matchingSpeechLocale(_ requested: String) -> Locale? {
    let canonical = tag(Locale(identifier: requested)).lowercased()
    return SFSpeechRecognizer.supportedLocales().first {
        tag($0).lowercased() == canonical
    }
}

func speechPermission() -> String {
    switch SFSpeechRecognizer.authorizationStatus() {
    case .authorized: return "authorized"
    case .notDetermined: return "not requested"
    case .denied: return "denied"
    case .restricted: return "restricted"
    @unknown default: return "unknown"
    }
}

func micPermission() -> String {
    switch AVCaptureDevice.authorizationStatus(for: .audio) {
    case .authorized: return "authorized"
    case .notDetermined: return "not requested"
    case .denied: return "denied"
    case .restricted: return "restricted"
    @unknown default: return "unknown"
    }
}

func diagnostic(requested: String?, locale: Locale?) {
    // Read status only. No authorization request, audio engine, or recognition task.
    let current = tag(Locale.current)
    print("Current system locale: \(current)")
    print("Requested speech locale: \(requested ?? current)")
    let recognizer = locale.flatMap { SFSpeechRecognizer(locale: $0) }
    print("Recognizer locale: \(recognizer.map { tag($0.locale) } ?? "unavailable")")
    print("On-device recognition: \(recognizer.map { $0.supportsOnDeviceRecognition ? "supported" : "unsupported" } ?? "unknown")")
    print("Speech service available now: \(recognizer.map { $0.isAvailable ? "yes" : "no" } ?? "unknown")")
    let speech = speechPermission()
    let mic = micPermission()
    print("Speech Recognition permission: \(speech)")
    print("Microphone permission: \(mic)")
    print("Permissions apply to the app hosting this terminal. No audio or recognition request was started.")
    if let chosen = locale {
        if recognizer?.supportsOnDeviceRecognition != true {
            print("On-device speech is not ready for \(tag(chosen)). Check another language tag you speak, or use --text.")
        } else if recognizer?.isAvailable != true {
            print("The speech service is not available now. Retry this check later or use --text.")
        }
    } else {
        print("Apple Speech does not list that locale. Try another language tag you speak, or use --text.")
    }
    if [speech, mic].contains(where: { $0 == "denied" || $0 == "restricted" }) {
        print("Check Privacy & Security in System Settings for this terminal, or use --text.")
    } else if recognizer?.supportsOnDeviceRecognition == true && recognizer?.isAvailable == true {
        print("These static checks do not prove microphone capture. Start a voice turn yourself to test it.")
    }
    print("No cloud fallback.")
}

final class Turn {
    let engine = AVAudioEngine()
    let request = SFSpeechAudioBufferRecognitionRequest()
    let recognizer: SFSpeechRecognizer
    var task: SFSpeechRecognitionTask?
    var listening = false

    init(locale: Locale) {
        guard let available = SFSpeechRecognizer(locale: locale) else {
            fail("Apple Speech could not initialize locale \(tag(locale)). Try --speech-check or --text.")
        }
        guard available.supportsOnDeviceRecognition else {
            fail("Apple Speech reports no on-device recognition for \(tag(available.locale)). Try --speech-check --locale en-US or --text.")
        }
        recognizer = available
        recognizer.queue = OperationQueue.main
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
    }

    func authorize() {
        SFSpeechRecognizer.requestAuthorization { permission in
            guard permission == .authorized else {
                fail("Speech Recognition permission is \(speechPermission()) for this terminal. Check Privacy & Security → Speech Recognition, or use --text.")
            }
            AVCaptureDevice.requestAccess(for: .audio) { granted in
                guard granted else {
                    fail("Microphone permission is \(micPermission()) for this terminal. Check Privacy & Security → Microphone, or use --text.")
                }
                DispatchQueue.main.async { self.start() }
            }
        }
    }

    func start() {
        guard recognizer.isAvailable && recognizer.supportsOnDeviceRecognition else {
            fail("Apple Speech is not currently available on device for \(tag(recognizer.locale)). Run --speech-check in this terminal, or use --text.")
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
            if let error = error {
                self.stopListening()
                let details = error as NSError
                // Only report the framework domain/code, never transcripts or raw error payloads.
                let knownDomains = ["kAFAssistantErrorDomain", "SFSpeechErrorDomain", "NSOSStatusErrorDomain"]
                let domain = knownDomains.contains(details.domain) ? details.domain : "Apple Speech"
                fail("Local transcription failed (\(domain) \(details.code)). Check --speech-check, or use --text.")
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

var args = ArraySlice(CommandLine.arguments.dropFirst())
let check = args.first == "--speech-check"
if check { args = args.dropFirst() }
let requested: String?
if args.isEmpty {
    requested = nil
} else if args.count == 2, args.first == "--locale" {
    requested = args.last
} else {
    fail("Use --speech-check and/or --locale <language-tag>.")
}
let locale: Locale?
if let requested = requested {
    locale = matchingSpeechLocale(requested)
} else {
    locale = Locale.current
}
if check {
    diagnostic(requested: requested, locale: locale)
    exit(0)
}

guard isatty(STDIN_FILENO) == 1 else { fail("Use an interactive terminal.") }
guard let chosenLocale = locale else {
    fail("Apple Speech does not list locale \(requested ?? "unknown"). Run --speech-check, try another locale, or use --text.")
}
let turn = Turn(locale: chosenLocale)
turn.authorize()
dispatchMain()
