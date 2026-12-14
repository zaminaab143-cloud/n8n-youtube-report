import csv
from pathlib import Path
from ytsc.transcription.base import Transcript,Segment,Word
from ytsc.subtitles.srt import transcript_to_srt,write_srt,parse_srt
from scripts.premiere_markers import write_markers

def test_premiere_csv_fields_and_types(tmp_path):
    scenes=[{'scene':1,'start':0,'end':4.1,'narration':'A door opens.','flat_zone_alert':True}]
    p=write_markers(scenes,str(tmp_path/'markers.csv'),flat_limit=3)
    with open(p,encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    assert {'Marker Name','Description','In','Out','Duration','Marker Type'} <= set(rows[0])
    assert any(r['Marker Type']=='Pacing' for r in rows)

def test_caption_srt_round_trip_word_timestamps():
    words=[Word('Hello',0,0.5),Word('world.',0.5,1)]
    tr=Transcript('en',[Segment('Hello world.',0,1,words)],words,'Hello world.','test')
    cues=transcript_to_srt(tr)
    parsed=parse_srt(write_srt(cues))
    assert parsed and parsed[0].text=='Hello world.'
    assert parsed[0].start==0 and parsed[0].end==1
