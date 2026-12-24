"""junta.py a.png b.png… : las reúne en m.png"""
import sys
from PIL import Image
f=sys.argv[1:]; o=Image.new("RGB",(640*min(3,len(f)),400*((len(f)+2)//3)))
for i,n in enumerate(f): o.paste(Image.open(n).convert("RGB").resize((640,400)),(i%3*640,i//3*400))
o.save("m.png")
