#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
ffmpeg -hide_banner -loglevel error -n \
  -i '츠기도코_여행광고_10초.mp4' -i '츠기도코 일본 여행 로고.png' -i '코디세이.png' \
  -filter_complex '
    [0:v]scale=1080:608,setsar=1,pad=1080:1920:0:656:black[canvas];
    color=c=0xfff5e5:s=560x234:r=30:d=10[top_bg];
    [1:v]scale=560:-1[top_mark];
    [top_bg][top_mark]overlay=(W-w)/2:(H-h)/2[top];
    color=c=white:s=352x126:r=30:d=10[bottom_bg];
    [2:v]scale=272:76[bottom_mark];
    [bottom_bg][bottom_mark]overlay=(W-w)/2:(H-h)/2[bottom];
    [canvas][top]overlay=(W-w)/2:(656-h)/2[upper];
    [upper][bottom]overlay=(W-w)/2:1264+(656-h)/2[v]' \
  -map '[v]' -map 0:a:0 -c:v libx264 -crf 17 -preset fast -pix_fmt yuv420p \
  -c:a copy -movflags +faststart '츠기도코_여행광고_10초_9x16.mp4'
