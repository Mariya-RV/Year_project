import Foundation
import Vision

struct Box: Encodable {
    let text: String
    let x, y, w, h: CGFloat
}

struct Page: Encodable {
    let revision: Int
    let seconds: Double
    let boxes: [Box]
}

do {
    let image = FileHandle.standardInput.readDataToEndOfFile()
    let start = ProcessInfo.processInfo.systemUptime
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["ru-RU", "en-US"]
    try VNImageRequestHandler(data: image).perform([request])
    let boxes: [Box] = (request.results ?? []).compactMap { item in
        guard let match = item.topCandidates(1).first else { return nil }
        let rect = item.boundingBox
        return Box(text: match.string, x: rect.minX, y: 1 - rect.midY,
                   w: rect.width, h: rect.height)
    }
    let page = Page(revision: request.revision,
                    seconds: ProcessInfo.processInfo.systemUptime - start,
                    boxes: boxes)
    FileHandle.standardOutput.write(try JSONEncoder().encode(page))
} catch {
    exit(1)
}
