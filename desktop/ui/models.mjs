const disclosures = {
  faces: ['github.com/opencv/opencv_zoo · models',
    'OpenCV Zoo lists YuNet under MIT and SFace under Apache 2.0.'],
  visual: ['huggingface.co/immich-app/ViT-B-16-SigLIP2__webli',
    'This converted model has no license listed on its model card. Check the terms before use. If unsure, cancel.'],
  speech: ['huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo',
    'The converted Whisper model card lists the MIT license.']
};

export function downloadNotice(kind, bytes) {
  const [source, terms] = disclosures[kind];
  const size = Math.ceil(bytes / 1000000).toLocaleString() + ' MB';
  return [source + ' · up to ' + size, terms + '\n\n' +
    'MemoryLens downloads missing or damaged files over HTTPS and checks their SHA-256 hashes. ' +
    'The host and its download providers can see your IP address and which files you request. ' +
    'No library content is sent. You can run analysis offline after downloading.'];
}

export function componentNotice(components) {
  const bytes = components.reduce((sum, item) => sum + item.size, 0);
  const size = (Math.ceil(bytes / 100000) / 10).toLocaleString() + ' MB';
  const packages = components.map(item => item.name).join(' and ');
  const terms = components.some(item => item.name.startsWith('CTranslate2'))
    ? 'Speech includes native libraries from the CTranslate2 package. On x64 these include Intel OpenMP and NVIDIA cuDNN. '
    : '';
  return [packages + ' · ' + size,
    'Download executable components from PyPI (files.pythonhosted.org) for this Windows account? ' +
    'Other features reuse them offline. Model files are separate.\n\n' + terms +
    'Package and third-party license terms apply. MemoryLens checks SHA-256 hashes before use. ' +
    'The provider sees your IP address and requested files. No photos, videos or library data are sent. ' +
    'You can cancel and keep browsing.'];
}
