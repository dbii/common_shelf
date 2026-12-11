// OCR page images with the macOS Vision framework.
// Usage: swift capture/ocr.swift <image>...   -> TSV on stdout: file, line#, x, y, width, text
import Foundation
import Vision
import AppKit

for path in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        FileHandle.standardError.write("cannot read \(path)\n".data(using: .utf8)!); continue
    }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = false
    req.recognitionLanguages = ["en-US", "fr-FR", "es-ES"]
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    let obs = (req.results ?? []).sorted { $0.boundingBox.maxY > $1.boundingBox.maxY }
    var n = 0
    for o in obs {
        guard let t = o.topCandidates(1).first else { continue }
        n += 1
        let b = o.boundingBox
        let name = (path as NSString).lastPathComponent
        print("\(name)\t\(n)\t\(String(format: "%.4f", b.minX))\t\(String(format: "%.4f", 1 - b.maxY))\t\(String(format: "%.4f", b.width))\t\(t.string)")
    }
}
