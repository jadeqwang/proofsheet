# Sixteenths or eighths? Per sixteenth slot of bars 5-6, the onset strength (level jump) of each figure pitch (free).
import librosa, numpy as np, json, warnings; warnings.filterwarnings('ignore')
sr=22050; hop=64; T0=66.0
res={}
for label,src in (('other','analysis/m2sm/stems/htdemucs/Proof_m2sm/other.wav'),('mix','inputs/Proof (-2sm).wav')):
    x,_=librosa.load(src,sr=sr,offset=T0,duration=9.0)
    tune=librosa.estimate_tuning(y=x,sr=sr)
    C=np.abs(librosa.cqt(x,sr=sr,hop_length=hop,fmin=librosa.note_to_hz('C3'),n_bins=48,bins_per_octave=12,tuning=tune))
    t=librosa.frames_to_time(np.arange(C.shape[1]),sr=sr,hop_length=hop)+T0
    L=np.log1p(50*C/C.max())
    six=0.6045/4
    print('==',label,'tuning %.2f'%tune)
    for bar,start,pitches in ((5,68.30,['Bb4','F5','Gb5']),(6,70.724,['F5','Bb5','Db6','Eb6'])):
        print('bar',bar,'slot: '+' '.join('%5d'%k for k in range(16)))
        for p in pitches:
            b=librosa.note_to_midi(p)-48; row=[]
            for k in range(16):
                tk=start+k*six
                pre=L[b][(t>=tk-0.07)&(t<tk-0.01)].mean(); post=L[b][(t>=tk+0.01)&(t<tk+0.09)].max()
                row.append(post-pre)
            res[f'{label}_bar{bar}_{p}']=[round(float(v),3) for v in row]
            print('%4s        '%p+' '.join('%5.2f'%v for v in row))
json.dump(res,open('media/audio/notes/verify_slots.json','w'))
