'use strict';
(() => {
  const video = document.querySelector('.watch-page video');
  if (!video) return;
  const offset = (value) => /^\d{1,5}(?:\.\d{1,3})?$/.test(value ?? '') ? Number(value) : null;
  function seek(seconds) {
    const apply = () => {
      if (Number.isFinite(video.duration) && seconds < video.duration) video.currentTime = seconds;
    };
    if (video.readyState > 0) apply();
    else video.addEventListener('loadedmetadata', apply, {once: true});
  }
  const urlOffset = () => offset(new URL(location.href).searchParams.get('t'));
  let activeOffset = urlOffset();
  if (activeOffset !== null) seek(activeOffset);
  addEventListener('popstate', (event) => {
    const previousOffset = activeOffset;
    activeOffset = urlOffset();
    const resumeAt = event.state?.watchResumeTime;
    if (activeOffset !== null) seek(activeOffset);
    else if (previousOffset !== null && Number.isFinite(resumeAt) && resumeAt >= 0) seek(resumeAt);
  });
  document.querySelectorAll('[data-watch-offset]').forEach((link) => {
    link.addEventListener('click', (event) => {
      if (event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
      const value = offset(link.dataset.watchOffset);
      if (value === null) return;
      event.preventDefault();
      // The untimed entry has no URL offset to restore on Back.
      if (urlOffset() === null) {
        history.replaceState({...history.state, watchResumeTime: video.currentTime}, '');
      }
      history.pushState(null, '', link.href);
      activeOffset = value;
      seek(value);
      video.scrollIntoView({block: 'center'});
    });
  });
})();
