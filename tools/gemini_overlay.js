// Run in the Gemini tab with the Chrome JS tool. Defines window.__show(i) and window.__hide().
// __show(0) shows the NEWEST generated image (1 = the one before, ...) at a fixed 1208x674 CSS px box
// in the top-left corner, so four zoom captures of 604x337 each can be stitched (tools/stitch.py).
window.__show = function (i) {
  window.__hide();
  const imgs = [...document.querySelectorAll('img')].filter(im => im.naturalWidth >= 512 && /googleusercontent|blob:|data:image/.test(im.src));
  const im = imgs[imgs.length - 1 - (i || 0)];
  if (!im) return 'no image';
  const box = document.createElement('div');
  box.id = '__ov';
  box.style.cssText = 'position:fixed;left:0;top:0;width:1208px;height:674px;z-index:2147483647;background:#000;';
  const c = document.createElement('img');
  c.src = im.src;
  c.style.cssText = 'width:100%;height:100%;object-fit:cover;display:block;';
  box.appendChild(c);
  document.body.appendChild(box);
  return im.naturalWidth + 'x' + im.naturalHeight + ' count ' + imgs.length;
};
window.__hide = function () { document.getElementById('__ov')?.remove(); return 'hidden'; };
'ready';
