const platformNote = document.querySelector('#platform-note');
const isMac = /Mac|iPhone|iPad/.test(navigator.userAgent);
const isWindows = /Windows/.test(navigator.userAgent);

if (isMac) {
  platformNote.textContent = 'Your Mac is ready for the preview. macOS 14 or newer is required.';
} else if (isWindows) {
  platformNote.textContent = 'The macOS preview is available now. The native Windows build is still being tested.';
}

document.querySelector('#year').textContent = new Date().getFullYear();

const demoVideo = document.querySelector('#demo-video');
if (demoVideo && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
  demoVideo.pause();
  demoVideo.removeAttribute('autoplay');
}
