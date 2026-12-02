// Альтрон: микрофон с эхоподавлением macOS (Voice Processing, как в FaceTime) + воспроизведение голоса.
// Голос Альтрона играет через этот же движок, поэтому macOS вычитает его из микрофона —
// «стоп» хозяина слышно даже когда динамики громче его голоса.
//
// stdout: микрофон, float32 моно 16 кГц, непрерывно (по 480 отсчётов = 30 мс).
// stdin:  пакеты [тип 1 байт][длина uint32 LE][данные]:
//           P — PCM int16 моно 22050 Гц в очередь воспроизведения
//           F — сразу замолчать (сбросить очередь)
//           Q — выход
// stderr: служебные строки ("ready <rate> <channels>", ошибки).
// Сборка: swiftc -O core/aec/aec.swift -o core/aec/aec
import AVFoundation
import Foundation

setvbuf(stdout, nil, _IONBF, 0)
func say(_ s: String) { FileHandle.standardError.write((s + "\n").data(using: .utf8)!) }

let engine = AVAudioEngine()
let input = engine.inputNode
_ = engine.outputNode
_ = engine.mainMixerNode          // узлы вывода должны существовать до включения Voice Processing
do {
    try input.setVoiceProcessingEnabled(true)
    if !engine.outputNode.isVoiceProcessingEnabled { try engine.outputNode.setVoiceProcessingEnabled(true) }
} catch {
    say("error vp \(error)")
    exit(2)
}
if #available(macOS 14.0, *) {
    // не приглушать музыку/видео хозяина, пока слушаем
    input.voiceProcessingOtherAudioDuckingConfiguration =
        AVAudioVoiceProcessingOtherAudioDuckingConfiguration(enableAdvancedDucking: true, duckingLevel: .min)
}
let player = AVAudioPlayerNode()
engine.attach(player)
let playFmt = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 22050, channels: 1, interleaved: false)!
engine.connect(player, to: engine.mainMixerNode, format: playFmt)

let inFmt = input.outputFormat(forBus: 0)
let monoIn = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: inFmt.sampleRate, channels: 1, interleaved: false)!
let outFmt = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false)!
let conv = AVAudioConverter(from: monoIn, to: outFmt)!
let out = FileHandle.standardOutput

input.installTap(onBus: 0, bufferSize: 1024, format: inFmt) { buf, _ in
    guard let ch = buf.floatChannelData else { return }
    let n = Int(buf.frameLength)
    guard let mono = AVAudioPCMBuffer(pcmFormat: monoIn, frameCapacity: AVAudioFrameCount(n)) else { return }
    mono.frameLength = AVAudioFrameCount(n)
    memcpy(mono.floatChannelData![0], ch[0], n * 4)          // канал 0 — уже очищенный голос
    let cap = AVAudioFrameCount(Double(n) * 16000 / inFmt.sampleRate + 32)
    guard let res = AVAudioPCMBuffer(pcmFormat: outFmt, frameCapacity: cap) else { return }
    var fed = false
    var err: NSError?
    conv.convert(to: res, error: &err) { _, status in
        if fed { status.pointee = .noDataNow; return nil }
        fed = true
        status.pointee = .haveData
        return mono
    }
    let m = Int(res.frameLength)
    if m > 0 {
        out.write(Data(bytes: res.floatChannelData![0], count: m * 4))
    }
}

engine.prepare()
do {
    try engine.start()
} catch {
    say("error start \(error)")
    exit(3)
}
player.play()
say("ready \(Int(inFmt.sampleRate)) \(inFmt.channelCount)")

let inp = FileHandle.standardInput
func readExact(_ n: Int) -> Data? {
    var d = Data()
    while d.count < n {
        let chunk = inp.readData(ofLength: n - d.count)
        if chunk.isEmpty { return nil }
        d.append(chunk)
    }
    return d
}

while true {
    guard let head = readExact(5) else { break }
    let kind = head[0]
    let len = Int(head[1]) | Int(head[2]) << 8 | Int(head[3]) << 16 | Int(head[4]) << 24
    let body = len > 0 ? (readExact(len) ?? Data()) : Data()
    switch kind {
    case UInt8(ascii: "P"):
        let frames = body.count / 2
        if frames == 0 { continue }
        guard let pb = AVAudioPCMBuffer(pcmFormat: playFmt, frameCapacity: AVAudioFrameCount(frames)) else { continue }
        pb.frameLength = AVAudioFrameCount(frames)
        let dst = pb.floatChannelData![0]
        body.withUnsafeBytes { raw in
            let src = raw.bindMemory(to: Int16.self)
            for i in 0..<frames { dst[i] = Float(src[i]) / 32768 }
        }
        player.scheduleBuffer(pb, completionHandler: nil)
        if !player.isPlaying { player.play() }
    case UInt8(ascii: "F"):
        // плавно погасить ~25 мс (без щелчка посреди волны), сбросить очередь, вернуть громкость
        for i in stride(from: 4, through: 0, by: -1) {
            player.volume = Float(i) / 5
            usleep(5000)
        }
        player.stop()
        player.volume = 1
        player.play()
    case UInt8(ascii: "Q"):
        engine.stop()
        exit(0)
    default:
        break
    }
}
engine.stop()
