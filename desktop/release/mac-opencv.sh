#!/bin/bash
# Build only the Mac image and face modules. Run in an anonymous build root.
set -euo pipefail
case "$PWD" in /private/tmp/*) ;; *) echo 'Run inside a new /private/tmp directory' >&2; exit 2;; esac
archive=opencv_python_headless-5.1.0.95.tar.gz
if [[ ! -f $archive ]]; then
  curl -fsSL "https://files.pythonhosted.org/packages/6b/51/33b8c7255f3bdd920d6238aa478faf1e2136d5a51f17d826c13902ca7195/$archive" -o "$archive"
fi
echo "9002add14b121b9a0d64dcaff48e5cac69a7987efcf2847f7db075c2d3b9633b  $archive" | shasum -a 256 -c -
tar xf "$archive"
python3.13 -m venv env
env/bin/python -m pip install --only-binary=:all: numpy==2.6.0 cmake==3.31.6 ninja==1.13.0
export PATH="$PWD/env/bin:$PATH"
cmake -S opencv_python_headless-5.1.0.95/opencv -B build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PWD/install" \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=12.0 -DBUILD_LIST=core,imgproc,imgcodecs,dnn,objdetect,calib,python3 \
  -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF \
  -DBUILD_EXAMPLES=OFF -DBUILD_opencv_apps=OFF -DPYTHON3_EXECUTABLE="$PWD/env/bin/python" \
  -DPYTHON3_PACKAGES_PATH="$PWD/install" -DOPENCV_PYTHON3_INSTALL_PATH="$PWD/install" \
  -DWITH_FFMPEG=OFF -DWITH_AVFOUNDATION=OFF -DWITH_GSTREAMER=OFF -DWITH_IPP=OFF \
  -DWITH_OPENEXR=OFF -DWITH_OPENJPEG=OFF -DWITH_WEBP=OFF -DWITH_TIFF=OFF -DWITH_AVIF=OFF \
  -DWITH_JPEG=ON -DBUILD_JPEG=ON -DWITH_PNG=ON -DWITH_ADE=OFF -DWITH_KLEIDICV=OFF \
  -DWITH_OPENCL=OFF -DWITH_LAPACK=OFF -DWITH_EIGEN=OFF -DWITH_TBB=OFF
ninja -C build -j"${JOBS:-4}" install
# OpenCV generates absolute loader paths. Resolve the extension beside the loader.
echo 'BINARIES_PATHS = []' >install/cv2/config.py
echo 'PYTHON_EXTENSIONS_PATHS = [os.path.join(LOADER_DIR, "python-3.13")] + PYTHON_EXTENSIONS_PATHS' >install/cv2/config-3.13.py
PYTHONPATH="$PWD/install" python -c 'import cv2; assert cv2.FaceDetectorYN and cv2.FaceRecognizerSF and not hasattr(cv2, "VideoCapture")'
