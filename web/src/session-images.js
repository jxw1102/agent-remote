// Compatibility with daemons that serve linked files but have no attachments.
export function linkedSessionImages(text, cwd = "") {
  const clean = String(text || "").replace(/```[^\n]*\n[\s\S]*?```|~~~[^\n]*\n[\s\S]*?~~~/g, "");
  const links = /!?\[([^\]\n]*)\]\(\s*(<[^>]+>|[^)\n]+)\s*\)/g;
  const images = [], seen = new Set();
  for (const match of clean.matchAll(links)) {
    let path = match[2].startsWith("<") ? match[2].slice(1, -1) : match[2].replace(/\s+["'].*$/, "");
    try { path = decodeURIComponent(path); } catch { continue; }
    path = path.replace(/^(?:sandbox:|file:\/\/)/, "").replace(/(?:#L\d+(?:-L?\d+)?|:\d+(?::\d+)?)$/, "");
    if (/^[a-z][a-z\d+.-]*:/i.test(path) || path.startsWith("//") || !/\.(png|jpe?g|gif|webp|bmp)$/i.test(path)) continue;
    if (!path.startsWith("/")) {
      if (!cwd) continue;
      path = new URL(path, "http://host" + cwd.replace(/\/$/, "") + "/").pathname;
      path = decodeURIComponent(path);
    }
    if (seen.has(path)) continue;
    seen.add(path);
    images.push({ id: "linked:" + path, name: path.split("/").pop(), legacyPath: path, caption: match[1] });
    if (images.length >= 16) break;
  }
  return images;
}
