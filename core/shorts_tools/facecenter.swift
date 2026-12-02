// Находит лица на кадрах (macOS Vision). Печатает: имя_файла x_центра(0..1) площадь  или  имя_файла -
import Foundation
import Vision
import AppKit

for path in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("\(path) -"); continue }
    let req = VNDetectFaceRectanglesRequest()
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    let faces = (req.results ?? []).sorted { $0.boundingBox.width * $0.boundingBox.height > $1.boundingBox.width * $1.boundingBox.height }
    if let f = faces.first {
        print("\(path) \(f.boundingBox.midX) \(f.boundingBox.width * f.boundingBox.height)")
    } else { print("\(path) -") }
}
