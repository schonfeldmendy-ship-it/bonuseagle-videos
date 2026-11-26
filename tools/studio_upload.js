// Run inside the YouTube Studio upload dialog (Create -> Upload videos), via the Chrome JS tool.
// Set SHA, SLUG, PARTS first. Pulls the video parts from this public repo and drops the file into Studio's picker.
// Check progress afterwards with: window.__up
window.__up = 'starting';
(async () => {
  const SHA = '__SHA__', SLUG = '__SLUG__', PARTS = __PARTS__;
  const base = 'https://raw.githubusercontent.com/schonfeldmendy-ship-it/bonuseagle-videos/' + SHA + '/up/' + SLUG + '/part';
  const blobs = [];
  for (let i = 0; i < PARTS; i++) {
    const r = await fetch(base + String(i).padStart(2, '0'));
    if (!r.ok) { window.__up = 'fetch failed part ' + i + ' status ' + r.status; return; }
    blobs.push(await r.blob());
    window.__up = 'fetched ' + (i + 1) + ' of ' + PARTS;
  }
  const file = new File(blobs, SLUG + '.mp4', { type: 'video/mp4' });
  const inp = document.querySelector('ytcp-uploads-file-picker input[type=file]') || document.querySelector('input[type=file]');
  if (!inp) { window.__up = 'no file input: open Create -> Upload videos first'; return; }
  const dt = new DataTransfer(); dt.items.add(file);
  inp.files = dt.files;
  inp.dispatchEvent(new Event('change', { bubbles: true }));
  window.__up = 'handed to Studio, size MB ' + Math.round(file.size / 1e6);
})();
'started';
