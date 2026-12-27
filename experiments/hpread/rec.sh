#!/bin/bash
# rec.sh name seconds → 錄影並直接判讀
cd "$(dirname "$0")"
V="$HOME/Documents/夢戰錄影"; mkdir -p "$V"
[ -e "$V/$1.mkv" ] && { echo "已有同名錄影 $1，請換名稱"; exit 1; }
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
ffmpeg -hide_banner -loglevel error -y -filter_complex "gfxcapture=window_exe='(?i)^langrisser\.exe$':max_framerate=60:capture_cursor=0,hwdownload,format=bgra,crop=floor(iw/2)*2:1040:0:0,format=yuv420p" -t $2 -c:v libx264 -preset ultrafast -crf 20 "$V/$1.mkv"
python rd.py $1
