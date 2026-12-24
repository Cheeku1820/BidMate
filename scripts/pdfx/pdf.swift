import PDFKit
import AppKit
// usage: pdfx <file.pdf> <outprefix> [pages like 1,3,5-8] [width px, default 3000]
// always writes <outprefix>.txt (all pages' text, with [[pN]] markers); renders PNGs only for listed pages
let a = CommandLine.arguments
if a.count < 3 { print("usage: pdfx <file.pdf> <outprefix> [pages e.g. 1,3,5-8] [width]"); exit(1) }
guard let doc = PDFDocument(url: URL(fileURLWithPath: a[1])) else { print("cannot open"); exit(1) }
let out = a[2]
var all = ""
for i in 0..<doc.pageCount { all += "\n[[p\(i+1)]]\n" + (doc.page(at: i)?.string ?? "") }
try! all.write(toFile: out + ".txt", atomically: true, encoding: .utf8)
print(a[1].split(separator:"/").last!, "pages:", doc.pageCount)
if a.count > 3 {
  var pages: [Int] = []
  for part in a[3].split(separator: ",") {
    let r = part.split(separator: "-").compactMap { Int($0) }
    if r.count == 2 { pages += Array(r[0]...r[1]) } else if r.count == 1 { pages.append(r[0]) }
  }
  let w = CGFloat(a.count > 4 ? Double(a[4]) ?? 3000 : 3000)
  for n in pages where n >= 1 && n <= doc.pageCount {
    let p = doc.page(at: n-1)!; let b = p.bounds(for: .mediaBox)
    let img = p.thumbnail(of: NSSize(width: w, height: w*b.height/b.width), for: .mediaBox)
    let rep = NSBitmapImageRep(data: img.tiffRepresentation!)!
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "\(out)_p\(n).png"))
  }
}
