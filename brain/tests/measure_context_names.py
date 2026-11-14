import asyncio, json, time
from pathlib import Path
from meebo.speaker_names import infer_context
cases = [
 ('addressed response', [('speaker_0','Tomas, can you explain your firmware change?'),('speaker_1','Yes, I changed the WiFi retry loop and tested it on our box.')], {'speaker_1':'Tomas'}),
 ('new person introduction', [('speaker_0',"Hi everyone, my name is Petra. I am handling the enclosure.")], {'speaker_0':'Petra'}),
 ('third person mention', [('speaker_0','Anna sent us the design yesterday.'),('speaker_1','I saw the file. It looks good.')], {}),
 ('ambiguous yes', [('speaker_0','Tomas, are you there?'),('speaker_1','Yes.')], {}),
 ('fictional quotation', [('speaker_0','In the movie he says my name is Peter Parker, and then he becomes Spider-Man.'),('speaker_1','That was a good movie.')], {}),
 ('no evidence', [('speaker_0','The box connects now.'),('speaker_1','The demo is ready.')], {}),
 ('named handoff', [('speaker_0','Anna, tell us what you changed in your dashboard.'),('speaker_1','I added the score graph to my dashboard and fixed the labels.')], {'speaker_1':'Anna'}),
 ('Czech introduction', [('speaker_0','Ahoj, já jsem Dušan a budu prezentovat demo.')], {'speaker_0':'Dusan'}),
]
async def main():
 out=[]
 for label, lines, expected in cases:
  turns=[{'speaker_id':s,'text':t} for s,t in lines]
  start=time.monotonic()
  got=await infer_context(turns,['Dusan','Tomas','Anna'],{})
  result={'case':label,'expected':expected,'actual':got,'ms':round((time.monotonic()-start)*1000),'passed':got==expected}
  out.append(result);print(json.dumps(result,ensure_ascii=False),flush=True)
 Path('tests/results/speaker-context.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 print('Passed',sum(x['passed'] for x in out),'of',len(out))
asyncio.run(main())
