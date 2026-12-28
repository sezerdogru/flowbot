// flowbot klasöründe bir kez çalıştır: node uygula.js
const fs = require("fs");
let s = fs.readFileSync("index.html", "utf8");

if (!s.includes("akis/dagitim-hesap.js")) {
  const script = '<script src="test/dagitim.js"></script>';
  const dugme = /(<button id="dagit-test"[^>]*?)\s+disabled>/;
  const yazi = /(>2<\/span\s*>[\s\S]*?Dağıtım<\/b>[\s\S]*?)Henüz boş\./;
  if (!s.includes(script) || !dugme.test(s) || !yazi.test(s)) {
    console.error("index.html beklenen gibi değil, hiçbir şey değiştirilmedi.");
    process.exit(1);
  }
  s = s.replace(script, '<script src="akis/dagitim-hesap.js"></script>\n    ' + script);
  s = s.replace(dugme, "$1>");
  s = s.replace(yazi, "$1Sahte verilerle dener.");
  fs.writeFileSync("index.html", s);
}
console.log("index.html hazır.");
