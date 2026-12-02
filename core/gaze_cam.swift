// Альтрон — «камера внимания»: маленький помощник, который по кадру встроенной камеры говорит,
// есть ли лицо и куда повёрнута голова. Всё локально (Apple Vision): кадры не сохраняются и никуда не уходят,
// наружу отдаются только числа (поворот головы в градусах).
//
// Отдельное приложение (~/Applications/AltronGaze.app), чтобы macOS спросила доступ к камере один раз
// и не пришлось переподписывать Altron.app (иначе слетели бы микрофон и Универсальный доступ).
// Собирает и запускает core/gaze.py.
//
//   AltronGaze                 — служба: UDP 127.0.0.1:47811, команды begin / get / end / ping / quit
//   AltronGaze --image a.jpg…  — разбор файлов без камеры (для selftest), по строке JSON на файл
//   AltronGaze --status        — состояние доступа к камере
import AppKit
import AVFoundation
import Foundation
import Vision

let PORT: UInt16 = 47811
let MAX_ON = 13.0          // камера сама гаснет через столько секунд после begin (страховка)
let STEP = 0.1             // не чаще одного кадра в 0,1 с

func authName() -> String {
    switch AVCaptureDevice.authorizationStatus(for: .video) {
    case .authorized: return "ok"
    case .notDetermined: return "ask"
    case .denied: return "denied"
    case .restricted: return "restricted"
    @unknown default: return "unknown"
    }
}

func r1(_ x: Double) -> Double { (x * 10).rounded() / 10 }

/// Самое крупное лицо: [yaw°, pitch°, roll°, ширина 0…1, уверенность] или nil.
func faceIn(_ handler: VNImageRequestHandler) -> [Double]? {
    let req = VNDetectFaceRectanglesRequest()
    req.revision = VNDetectFaceRectanglesRequestRevision3
    do { try handler.perform([req]) } catch { return nil }
    guard let res = req.results, !res.isEmpty else { return nil }
    let f = res.max { $0.boundingBox.width < $1.boundingBox.width }!
    let d = 180.0 / Double.pi
    return [r1((f.yaw?.doubleValue ?? 0) * d), r1((f.pitch?.doubleValue ?? 0) * d), r1((f.roll?.doubleValue ?? 0) * d),
            (Double(f.boundingBox.width) * 1000).rounded() / 1000, (Double(f.confidence) * 100).rounded() / 100]
}

func jsonLine(_ obj: Any) -> String {
    let d = (try? JSONSerialization.data(withJSONObject: obj, options: [])) ?? Data("{}".utf8)
    return String(data: d, encoding: .utf8) ?? "{}"
}

final class Cam: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    let q = DispatchQueue(label: "gaze.session")
    let vq = DispatchQueue(label: "gaze.frames")
    let lock = NSLock()
    var session: AVCaptureSession?
    var frames: [Any] = []
    var t0 = Date()
    var first = -1.0
    var lastT = -1.0
    var gen = 0
    var err = ""

    func begin() {
        lock.lock(); gen += 1; let g = gen; frames = []; t0 = Date(); first = -1; lastT = -1; lock.unlock()
        q.async { if self.session == nil { self.start() } }
        DispatchQueue.global().asyncAfter(deadline: .now() + MAX_ON) {
            self.lock.lock(); let same = self.gen == g; self.lock.unlock()
            if same { self.end() }
        }
    }

    func end() {
        lock.lock(); gen += 1; lock.unlock()
        q.async {
            if let s = self.session { s.stopRunning(); self.session = nil }
        }
    }

    private func start() {
        guard AVCaptureDevice.authorizationStatus(for: .video) == .authorized else { err = "no_access"; return }
        let found = AVCaptureDevice.DiscoverySession(deviceTypes: [.builtInWideAngleCamera], mediaType: .video,
                                                     position: .unspecified).devices
        guard let dev = found.first(where: { !$0.isContinuityCamera }) else { err = "no_camera"; return }   // не iPhone
        guard let inp = try? AVCaptureDeviceInput(device: dev) else { err = "busy"; return }
        let s = AVCaptureSession()
        if s.canSetSessionPreset(.vga640x480) { s.sessionPreset = .vga640x480 }
        guard s.canAddInput(inp) else { err = "input"; return }
        s.addInput(inp)
        let out = AVCaptureVideoDataOutput()
        out.alwaysDiscardsLateVideoFrames = true
        out.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarFullRange]
        out.setSampleBufferDelegate(self, queue: vq)
        guard s.canAddOutput(out) else { err = "output"; return }
        s.addOutput(out)
        s.startRunning()
        err = s.isRunning ? "" : "not_running"      // крышка закрыта и т.п.
        session = s
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        lock.lock()
        let g = gen
        let now = Date().timeIntervalSince(t0)
        if now - lastT < STEP { lock.unlock(); return }
        lastT = now
        lock.unlock()
        guard let pb = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        let face = faceIn(VNImageRequestHandler(cvPixelBuffer: pb, orientation: .up, options: [:]))   // кадр живёт только здесь
        lock.lock()
        if g == gen {
            if first < 0 { first = now }
            frames.append(face as Any? ?? NSNull())
            if frames.count > 80 { frames.removeFirst() }
        }
        lock.unlock()
    }

    func snapshot() -> [String: Any] {
        lock.lock(); defer { lock.unlock() }
        return ["auth": authName(), "on": session != nil, "secs": r1(Date().timeIntervalSince(t0)),
                "first": (first * 100).rounded() / 100, "frames": frames, "err": err]
    }
}

func serve() {
    let fd = socket(AF_INET, SOCK_DGRAM, 0)
    var addr = sockaddr_in()
    addr.sin_family = sa_family_t(AF_INET)
    addr.sin_port = PORT.bigEndian
    addr.sin_addr.s_addr = inet_addr("127.0.0.1")
    let ok = withUnsafePointer(to: &addr) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
    }
    if ok != 0 { exit(0) }                       // уже запущен другой экземпляр
    if AVCaptureDevice.authorizationStatus(for: .video) == .notDetermined {
        AVCaptureDevice.requestAccess(for: .video) { _ in }     // единственный вопрос macOS про камеру
    }
    let cam = Cam()
    // прогреть Vision пустым кадром, чтобы первый настоящий кадр разбирался быстро
    if let ctx = CGContext(data: nil, width: 64, height: 64, bitsPerComponent: 8, bytesPerRow: 0,
                           space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue),
       let img = ctx.makeImage() {
        _ = faceIn(VNImageRequestHandler(cgImage: img, options: [:]))
    }
    Thread.detachNewThread {
        var buf = [UInt8](repeating: 0, count: 64)
        while true {
            var from = sockaddr_in()
            var len = socklen_t(MemoryLayout<sockaddr_in>.size)
            let n = withUnsafeMutablePointer(to: &from) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { recvfrom(fd, &buf, 64, 0, $0, &len) }
            }
            if n <= 0 { continue }
            let cmd = String(decoding: buf[0..<n], as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            var reply: String? = nil
            switch cmd {
            case "begin": cam.begin()
            case "get": reply = jsonLine(cam.snapshot())
            case "end": cam.end()
            case "ping": reply = jsonLine(["auth": authName(), "on": cam.session != nil])
            case "quit": cam.end(); DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { exit(0) }
            default: break
            }
            if let r = reply {
                let bytes = Array(r.utf8)
                _ = withUnsafePointer(to: &from) {
                    $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { sendto(fd, bytes, bytes.count, 0, $0, len) }
                }
            }
        }
    }
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    app.run()
}

let args = Array(CommandLine.arguments.dropFirst())
if args.first == "--status" {
    print(authName())
} else if args.first == "--image" {
    for p in args.dropFirst() {
        let t = Date()
        let face = faceIn(VNImageRequestHandler(url: URL(fileURLWithPath: p), options: [:]))
        print(jsonLine(["file": p, "face": face as Any? ?? NSNull(), "ms": r1(Date().timeIntervalSince(t) * 1000)]))
    }
} else {
    serve()
}
