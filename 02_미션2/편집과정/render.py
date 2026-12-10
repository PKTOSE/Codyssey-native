import subprocess as sp
from pathlib import Path
import sys
tmp = Path(__file__).resolve().parent
project = tmp.parent
output = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else tmp / '재렌더링.mp4'
args=['ffmpeg','-loglevel','error','-y']
for f in ['scene1.mp4','scene2v2.mp4','scene3.mp4','audio.wav','bgm.m4a']+[tmp/f's{i}.png' for i in range(4)]:
    args+=['-i',str(project / f)]
args+=['-loop','1','-framerate','30','-i',str(project / '츠기도코 일본 여행 로고.png')]
g=["[0:v]trim=start=1.65,setpts=PTS-STARTPTS,fps=30,trim=end_frame=60[a]","[1:v]trim=start=0.4,setpts=PTS-STARTPTS,fps=30,trim=end_frame=105[b]","[2:v]setpts=1.15*(PTS-STARTPTS),fps=30,tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame=135[c]","[a][b][c]concat=n=3:v=1:a=0[v0]"]
for i,(start,end) in enumerate([(0,1.9),(2.26,3.71),(3.8,5.24),(5.56,7.85)]):
    g.append(f"[v{i}][{5+i}:v]overlay=(W-w)/2:H-h-58:enable='between(t,{start},{end})'[v{i+1}]")
g+=["color=c=0xFFF4E3:s=1920x1080:r=30:d=10,format=rgba,colorchannelmixer=aa=0.81,fade=t=in:st=8.1:d=0.53:alpha=1[wash]","[v4][wash]overlay[v5]","[9:v]scale=860:-1,format=rgba,fade=t=in:st=8.1:d=0.53:alpha=1[logo]","[v5][logo]overlay=(W-w)/2:(H-h)/2:shortest=1[v]","[3:a]aresample=48000,pan=stereo|c0=c0|c1=c0,apad=whole_dur=10[voice]","[4:a]atrim=start=1:end=11,asetpts=PTS-STARTPTS,aresample=48000,volume=0.65,afade=t=in:d=0.25,afade=t=out:st=9.25:d=0.75[music]","[voice][music]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95:level=0:latency=1[audio]"]
sp.run(args+['-filter_complex',';'.join(g),'-map','[v]','-map','[audio]','-t','10','-c:v','libx264','-preset','veryfast','-crf','17','-pix_fmt','yuv420p','-c:a','aac','-b:a','256k','-movflags','+faststart',str(output)],check=True)
