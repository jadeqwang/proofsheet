# Merge the Suno stem MIDIs (media/audio/notes/stems/*.mid) into song_notes.{json,mid} and
# measure every note against the audio (level jump of that pitch at the note's onset, constant-Q, demucs `other` stem + mix).
#   .venv/bin/python media/audio/notes/build_notes.py <dir with mido>
import sys, json, glob, os, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, sys.argv[1]); import mido, librosa, numpy as np
SRC='media/audio/notes/stems/'; OUT='media/audio/notes/'
# Stems to merge: (label, midi file in SRC, Suno stem clip id). Read from SRC/stems.json ([[label, file, clip_id], ...]) when it
# exists; the list below is a placeholder example.
STEMS=[tuple(s) for s in json.load(open(SRC+'stems.json'))] if os.path.exists(SRC+'stems.json') else [
       ('keyboard_take1','suno_keyboard_stem_take1.mid','<keyboard stem clip id>'),('synth_take1','suno_synth_stem_take1.mid','<synth stem clip id>')]
MASTER=os.environ.get('SONG_MASTER_WAV','inputs/song.wav'); OTHER=os.environ.get('SONG_OTHER_STEM','analysis/stems/htdemucs/song/other.wav')
MASTER_CLIP=os.environ.get('SUNO_CLIP_ID','<master clip id>')
N=['C','Db','D','Eb','E','F','Gb','G','Ab','A','Bb','B']; notes=[]; merged=mido.MidiFile(type=1,ticks_per_beat=960)
for stem,fn,sid in STEMS:
    m=mido.MidiFile(SRC+fn); assert m.ticks_per_beat==960
    for ti,tr in enumerate(m.tracks):
        t=0; on={}; inst=''; nt=mido.MidiTrack(); nt.append(mido.MetaMessage('track_name',name=f'{stem}/track{ti}',time=0))
        for msg in tr:
            t+=msg.time
            if msg.type!='track_name': nt.append(msg)
            if msg.type=='program_change': inst=msg.program
            if msg.type=='note_on' and msg.velocity>0: on[msg.note]=(t,msg.velocity)
            elif msg.type in('note_off','note_on') and msg.note in on:
                t0,v=on.pop(msg.note); sec=lambda k:k*0.5/960      # Suno writes 120 BPM, 960 tpb: seconds = ticks / 1920
                notes.append(dict(t=round(sec(t0),3),dur=round(sec(t)-sec(t0),3),name=N[msg.note%12]+str(msg.note//12-1),midi=msg.note,vel=v,stem=stem,track=ti,program=inst))
        merged.tracks.append(nt)
merged.save(OUT+'song_notes.mid')
# audio check
sr=22050; hop=128
def cq(path):
    x,_=librosa.load(path,sr=sr); C=np.abs(librosa.cqt(x,sr=sr,hop_length=hop,fmin=librosa.note_to_hz('C1'),n_bins=84,bins_per_octave=12)); return np.log1p(50*C/C.max())
L=[cq(OTHER),cq(MASTER)]
tt=librosa.frames_to_time(np.arange(L[0].shape[1]),sr=sr,hop_length=hop)
for n in notes:
    b=n['midi']-24; js=[]
    if 0<=b<84:
        i0,i1,i2,i3=np.searchsorted(tt,[n['t']-0.08,n['t']-0.015,n['t']+0.005,n['t']+0.10])
        for Lx in L:
            js.append(float(Lx[b,i2:max(i3,i2+1)].max()-Lx[b,max(i0,0):max(i1,i0+1)].mean()))
    n['audio_jump']=round(max(js),2) if js else None
    n['confidence']='high' if js and max(js)>=1.0 else ('medium' if js and max(js)>=0.5 else 'low')
notes.sort(key=lambda n:(n['t'],n['midi']))
json.dump(dict(source=f'Suno Studio MIDI transcription of the Get Stems stems of the master (clip {MASTER_CLIP} = {MASTER}); see README.md',
  time='seconds of the master full mix', fields='t onset s; dur s; name (flats); midi number; vel 1-127; stem; track; program (GM); audio_jump = level jump of that pitch at the onset (log CQT, max of other stem and mix); confidence high >=1.0, medium >=0.5, low',
  stems={s:dict(file=f,suno_stem_clip=i) for s,f,i in STEMS},notes=notes),open(OUT+'song_notes.json','w'),indent=0)
import collections
print(len(notes),'notes',collections.Counter(n['stem'] for n in notes))
for lab,sel in (('intro melody 12.3-17.3 (keyboard_take1, vel>=69, >=F5)',lambda n:n['stem']=='keyboard_take1' and 12.2<n['t']<17.3 and n['vel']>=69 and n['midi']>=77),
                ('break figure 58.5-78 (synth_take1 track0)',lambda n:n['stem']=='synth_take1' and n['track']==0 and 58.5<n['t']<78.1),
                ('all keyboard_take1',lambda n:n['stem']=='keyboard_take1'),('all keyboard_take1 0-30',lambda n:n['stem']=='keyboard_take1' and n['t']<30),('all',lambda n:True)):
    s=[n for n in notes if sel(n)]; c=collections.Counter(n['confidence'] for n in s); print(lab,len(s),dict(c))
for n in notes:
    if n['stem']=='keyboard_take1' and 12.2<n['t']<17.3 and n['midi']>=77: print(n['t'],n['dur'],n['name'],n['vel'],n['audio_jump'],n['confidence'])
