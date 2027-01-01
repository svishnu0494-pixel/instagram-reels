"""Finds which built-in tune (soft_music speed, or playful_music) a finished Reel has and subtracts it. Used by new_music.py."""
import sys,subprocess,wave,numpy as np,importlib.util
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sp=importlib.util.spec_from_file_location("fr",Path(__file__).with_name("family_render.py"));fr=importlib.util.module_from_spec(sp);sp.loader.exec_module(fr)
SR=44100
def rd(p,ch=1,sr=SR,t=None): 
    a=np.frombuffer(subprocess.run(["ffmpeg","-v","error",*(["-t",str(t)] if t else []),"-i",str(p),"-ac",str(ch),"-ar",str(sr),"-f","f32le","-"],capture_output=True).stdout,np.float32).astype(float)
    return a.reshape(-1,ch) if ch>1 else a
f=sys.argv[1]; x=rd(f); best=[]
for kind in ("soft","play"):
  for bpm in (range(60,100,2) if kind=="soft" else [0]):
    p=Path("/tmp/t.wav")
    (fr.soft_music(p,12,None,bpm) if bpm else fr.playful_music(p,12)); m=rd(p); n=SR*11
    N=1<<20;c=np.fft.irfft(np.fft.rfft(x[:n],N)*np.conj(np.fft.rfft(m[:n],N)),N);c=c/np.linalg.norm(x[:n])/np.linalg.norm(m[:n]);c=np.r_[c[-9000:],c[:9000]];k=int(np.abs(c).argmax());best.append((round(float(abs(c[k])),3),kind,bpm,k-9000))
best.sort(reverse=True);print(f,len(x)/SR,best[:3])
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
if __name__=="__main__" and len(sys.argv)>2:
    _,kind,bpm,lag=best[0];secs=round(len(x)/SR,2);out=[]
    for lift in ([None]+[float(v) for v in sys.argv[3].split(",")] if len(sys.argv)>3 else [None]):
        p=Path("/tmp/t.wav")
        (fr.soft_music(p,secs,lift,bpm) if kind=="soft" else fr.playful_music(p,secs));y=remove(x,rd(p),lag);out.append((lift,y))
    for lift,y in out:
        L=lambda a:[int(round(20*np.log10(np.sqrt((a[i:i+22050]**2).mean())+1e-6))) for i in range(0,len(a)-22049,22050)]
        print(lift);print(L(x));print(L(y))
    import soundfile as sf
    sf.write(sys.argv[2],out[0][1].astype(np.float32),SR)
