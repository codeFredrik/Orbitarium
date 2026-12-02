export function supportsWebGL() {
  const canvas = document.createElement('canvas');
  const options = { alpha: false, antialias: false };

  try {
    return Boolean(canvas.getContext('webgl2', options) || canvas.getContext('webgl', options));
  } catch {
    return false;
  }
}
