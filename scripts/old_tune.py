"""Finds which built-in tune (soft_music speed, or playful_music) a finished Reel has and subtracts it. Used by new_music.py."""
import os,sys,subprocess,wave,numpy as np,importlib.util
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sp=importlib.util.spec_from_file_location("fr",Path(__file__).with_name("family_render.py"));fr=importlib.util.module_from_spec(sp);sp.loader.exec_module(fr)
SR=44100
def rd(p,ch=1,sr=SR,t=None): 
    a=np.frombuffer(subprocess.run(["ffmpeg","-v","error",*(["-t",str(t)] if t else []),"-i",str(p),"-ac",str(ch),"-ar",str(sr),"-f","f32le","-"],capture_output=True).stdout,np.float32).astype(float)
    return a.reshape(-1,ch) if ch>1 else a
f=sys.argv[1]; x=rd(f); best=[]
def low(a): return rd_low(a)
def rd_low(a):
    F=np.fft.rfft(a);k=np.fft.rfftfreq(len(a),1/SR);F[(k<110)|(k>1300)]=0;return np.fft.irfft(F,len(a))
n=SR*12;X=low(x[:n]);p=Path(f"/tmp/t{os.getpid()}.wav");N=1<<21;FX=np.fft.rfft(X,N)
for kind,bpm in [("play",0)]+[("soft",b) for b in range(56,112,2)]:          # the tune starts with the video (5 ms late)
    (fr.soft_music(p,13,None,bpm) if bpm else fr.playful_music(p,13)); m=low(rd(p)[:n])
    c=np.fft.irfft(FX*np.conj(np.fft.rfft(m,N)),N)[:2000]/np.linalg.norm(X)/np.linalg.norm(m);k=int(np.abs(c).argmax());best.append((round(float(abs(c[k])),3),kind,bpm,k))
best.sort(reverse=True);print(f,round(len(x)/SR,2),best[:3])
from scipy.signal import stft,istft
from scipy.ndimage import uniform_filter1d as uf
def remove(x,m,lag,rounds=2):
    m=np.r_[np.zeros(max(lag,0)),m[max(-lag,0):]];m=np.r_[m,np.zeros(len(x))][:len(x)]
    y=x
    for win,tw in ((8192,9),(4096,13))[:rounds]:
        kw=dict(fs=SR,nperseg=win,noverlap=win*7//8)
        X=stft(y,**kw)[2];M=stft(m,**kw)[2]
        C=X*np.conj(M);D=np.abs(M)**2
        sm=lambda a:uf(uf(a,tw,axis=1),3,axis=0)
        num=sm(C.real)+1j*sm(C.imag);den=sm(D);H=num/(den+1e-4*den.max(axis=1,keepdims=True)+1e-12)
        coh=np.abs(num)**2/(den*sm(np.abs(X)**2)+1e-15)
        y=istft(X-H*M*np.clip((coh-.05)/.25,0,1),**kw)[1][:len(x)];y=np.r_[y,np.zeros(len(x)-len(y))]
    return y
def tune(path,secs,kind,bpm,lag):
    """The exact old tune for the whole Reel; soft_music may turn "happy" (lift) at some point, found here."""
    if kind=="play": fr.playful_music(path,secs); return rd(path)
    fr.soft_music(path,secs,None,bpm);a=rd(path);fr.soft_music(path,secs,0,bpm);b=rd(path);st=int(120/bpm*SR);L=x[lag:]
    def co(m,i): u,w=low(L[i:i+st]),low(m[i:i+st]);q=min(len(u),len(w));return abs(u[:q]@w[:q])/(np.linalg.norm(u[:q])*np.linalg.norm(w[:q])+1e-9)
    g=range(0,min(len(a),len(L))-st,st);d=[co(a,i)-co(b,i) for i in g];tot=[sum(d[:j])-sum(d[j:]) for j in range(len(d)+1)];j=int(np.argmax(tot))
    if j==len(d): return a
    print("happy turn at",round(j*120/bpm,1));fr.soft_music(path,secs,j*120/bpm-.01,bpm);return rd(path)
