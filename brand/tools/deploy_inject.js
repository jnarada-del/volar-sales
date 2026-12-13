// Run in the Cloudflare Pages "Create deployment" tab (volar-mall). Fetches brand/deploy files from GitHub
// at commit SHA, builds an uncompressed zip in the page, and puts it in the ".zip" upload input.
const SHA = 'REPLACE_WITH_COMMIT_SHA';
const BASE = `https://raw.githubusercontent.com/jnarada-del/volar-sales/${SHA}/brand/`;
const list = await (await fetch(BASE + 'deploy-manifest.json')).json();
const crcT = new Uint32Array(256).map((_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
const crc32 = (u8) => { let c = 0xFFFFFFFF; for (let i = 0; i < u8.length; i++) c = crcT[(c ^ u8[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
const enc = new TextEncoder(); const parts = []; const central = []; let offset = 0;
for (const path of list) {
  const r = await fetch(BASE + 'deploy/' + path.split('/').map(encodeURIComponent).join('/'));
  if (!r.ok) throw new Error('fetch failed ' + r.status + ' ' + path);
  const data = new Uint8Array(await r.arrayBuffer()); const name = enc.encode(path); const crc = crc32(data);
  const lh = new DataView(new ArrayBuffer(30));
  lh.setUint32(0, 0x04034b50, true); lh.setUint16(4, 20, true); lh.setUint16(6, 0x0800, true); lh.setUint16(8, 0, true);
  lh.setUint32(14, crc, true); lh.setUint32(18, data.length, true); lh.setUint32(22, data.length, true); lh.setUint16(26, name.length, true);
  parts.push(new Uint8Array(lh.buffer), name, data);
  const ch = new DataView(new ArrayBuffer(46));
  ch.setUint32(0, 0x02014b50, true); ch.setUint16(4, 20, true); ch.setUint16(6, 20, true); ch.setUint16(8, 0x0800, true);
  ch.setUint32(16, crc, true); ch.setUint32(20, data.length, true); ch.setUint32(24, data.length, true); ch.setUint16(28, name.length, true);
  ch.setUint32(42, offset, true);
  central.push(new Uint8Array(ch.buffer), name);
  offset += 30 + name.length + data.length;
}
const cdSize = central.reduce((s, a) => s + a.length, 0);
const end = new DataView(new ArrayBuffer(22));
end.setUint32(0, 0x06054b50, true); end.setUint16(8, list.length, true); end.setUint16(10, list.length, true);
end.setUint32(12, cdSize, true); end.setUint32(16, offset, true);
const file = new File([...parts, ...central, new Uint8Array(end.buffer)], 'volar-deploy.zip', { type: 'application/zip' });
const inp = [...document.querySelectorAll('input[type=file]')].find(i => (i.accept || '').includes('zip'));
const dt = new DataTransfer(); dt.items.add(file); inp.files = dt.files;
inp.dispatchEvent(new Event('change', { bubbles: true }));
({ files: list.length, bytes: file.size });
