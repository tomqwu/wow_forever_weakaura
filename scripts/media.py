"""Package AI-painted masters into alpha-preserving WoW UI textures.

No generation occurs here. The built-in image_gen originals and prompts are
checked in under assets/ai/. This script extracts sprites, trims transparent
margins, resizes proportionally and converts formats.
"""
import io
from pathlib import Path
import cairosvg
from PIL import Image, ImageChops, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
MASTERS = ROOT / 'assets/ai'
ATLAS_CLASSES = ('WARRIOR','MAGE','PRIEST','ROGUE','DRUID','HUNTER','SHAMAN','PALADIN')

def export(directory, name, image, size, padding=0, trim=True):
    image = image.convert('RGBA')
    if trim:
        # Ignore virtually invisible alpha specks when locating the art;
        # retain the original alpha inside the crop, without thresholding it.
        box = image.getchannel('A').point(lambda a: 255 if a > 1 else 0).getbbox()
        if not box:
            raise ValueError(f'Empty generated asset: {name}')
        image = image.crop(box)
    image = ImageOps.contain(image, (size[0]-2*padding,size[1]-2*padding), Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA',size,(0,0,0,0))
    canvas.alpha_composite(image,((size[0]-image.width)//2,(size[1]-image.height)//2))
    canvas.save(directory/(name+'.png'))
    canvas.save(directory/(name+'.tga'),compression=None)

def solid(image, floor=0.02):
    """Clear every connected patch of visible pixels smaller than floor times
    the largest one: the stray specks a generated sheet leaves at its cell
    borders. Pixels in the patches that stay are untouched."""
    image=image.convert('RGBA')
    width,height=image.size
    alpha=image.getchannel('A').tobytes()
    label=[0]*(width*height); sizes=[0]
    for start in range(width*height):
        if alpha[start]<=8 or label[start]: continue
        sizes.append(0); n=len(sizes)-1; label[start]=n; stack=[start]
        while stack:
            at=stack.pop(); sizes[n]+=1
            x=at%width
            for step,ok in ((-1,x>0),(1,x<width-1),(-width,at>=width),(width,at<width*(height-1))):
                to=at+step
                if ok and alpha[to]>8 and not label[to]: label[to]=n; stack.append(to)
    keep=max(sizes)*floor
    mask=Image.frombytes('L',image.size,bytes(255 if (not n and alpha[i]<=8) or sizes[n]>=keep else 0 for i,n in enumerate(label)))
    image.putalpha(ImageChops.multiply(image.getchannel('A'),mask))
    return image

def vector(directory,name,body,width,height):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">{body}</svg>'
    (directory/(name+'.svg')).write_text(svg,encoding='utf-8',newline='\n')
    image = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode()))).convert('RGBA')
    export(directory,name,image,(width,height),trim=False)

def build(directory,classes):
    directory.mkdir(parents=True,exist_ok=True)
    atlas=Image.open(MASTERS/'class-seals-atlas.png').convert('RGBA')
    frame=Image.open(MASTERS/'resource-frame.png').convert('RGBA')
    for token in classes:
        if token=='WARLOCK':
            seal=Image.open(MASTERS/'warlock-seal.png')
        else:
            i=ATLAS_CLASSES.index(token)
            col,row=i%4,i//4
            box=(round(col*atlas.width/4),round(row*atlas.height/2),round((col+1)*atlas.width/4),round((row+1)*atlas.height/2))
            seal=atlas.crop(box)
        export(directory,'crest-'+token.lower(),seal,(256,256),padding=8)
        export(directory,'chassis-'+token.lower(),frame,(1024,256))
    export(directory,'icon-frame',Image.open(MASTERS/'icon-frame.png'),(128,128),trim=False)
    # 0.14.38 (user: "it's too complicate in small icon"): a simpler class
    # icon for the Minimal and Vertical styles' small seal, first as flat
    # glyphs. 0.14.39 (user, on the flat skull in game: "it's funny, redesign
    # 1st in here then send to the game addon asaset", then picked "A
    # Painted" and "Ship it"): one painted object per class with no ring.
    # Masters from the Figma generator on flat green, keyed by
    # scripts/chroma.py: a 4x2 sheet of eight classes, and the Warlock from
    # the top-left cell of the four-style sheet the user chose from. The
    # exported name stays glyph-<class>. Specks left by the sheet's cell
    # borders are dropped (solid() below); the art is not redrawn or tinted.
    emblems=Image.open(MASTERS/'class-emblems.png').convert('RGBA')
    options=Image.open(MASTERS/'warlock-emblem-options.png').convert('RGBA')
    for token in classes:
        if token=='WARLOCK':
            cell=options.crop((0,0,options.width//2,options.height//2))
        else:
            i=ATLAS_CLASSES.index(token)
            col,row=i%4,i//4
            cell=emblems.crop((round(col*emblems.width/4),round(row*emblems.height/2),round((col+1)*emblems.width/4),round((row+1)*emblems.height/2)))
        export(directory,'glyph-'+token.lower(),solid(cell),(256,256),padding=16)
    # 0.14.6 globe style. Masters generated with Figma's image generator on a
    # flat green background and keyed once by scripts/chroma.py (prompts and
    # raw downloads beside them). The ring keeps its full canvas so the liquid
    # opening stays centred; the band is trimmed like the chassis.
    # 0.14.9 (user: "looks ugly", then "Slim dark rail"): a slim ring and a
    # thin rail replace the heavy ring and the wide band. The file names stay
    # (globe-frame, globe-band) so an existing install picks them up without a
    # new texture path. The ring is trimmed to its own circle so the liquid
    # opening is a fixed share of the canvas (GLOBE_FILL / GLOBE_SIZE).
    export(directory,'globe-frame',Image.open(MASTERS/'globe-ring.png'),(256,256))
    export(directory,'globe-band',Image.open(MASTERS/'globe-rail.png'),(1024,256))
    # 0.14.14 (user: "can you have class related texture around globe?"):
    # one painted ornament per class (Figma generator, keyed). Each is cut as
    # a square centred on the image centre (the empty opening the globe sits
    # in), just wide enough for the art, so the opening stays centred.
    for token in ('WARRIOR','MAGE','PRIEST','ROGUE','DRUID','HUNTER','SHAMAN','PALADIN','WARLOCK'):
        art=Image.open(MASTERS/f'globe-ornament-{token.lower()}.png').convert('RGBA')
        x0,y0,x1,y1=art.getchannel('A').point(lambda a: 255 if a > 1 else 0).getbbox()
        cx,cy=art.width//2,art.height//2
        half=max(cx-x0,x1-cx,cy-y0,y1-cy)
        square=Image.new('RGBA',(2*half,2*half),(0,0,0,0))
        square.alpha_composite(art.crop((max(0,cx-half),max(0,cy-half),min(art.width,cx+half),min(art.height,cy+half))),
            (max(0,half-cx),max(0,half-cy)))
        export(directory,f'globe-ornament-{token.lower()}',square,(256,256),trim=False)
    # The liquid is greyscale (tinted in game); a round alpha makes the
    # vertical native fill read as a filling orb. 0.14.9: darker toward the
    # rim so the flat fill reads as a sphere.
    liquid=Image.open(MASTERS/'globe-liquid.png').convert('L').resize((256,256),Image.Resampling.LANCZOS)
    depth=Image.radial_gradient('L').resize((256,256),Image.Resampling.LANCZOS).point(lambda g: round(255*(1-.55*(g/255)**2)))
    liquid=ImageChops.multiply(liquid,depth)
    big=Image.new('L',(1024,1024),0)
    ImageDraw.Draw(big).ellipse((4,4,1019,1019),fill=255)
    orb=Image.merge('RGBA',(liquid,liquid,liquid,big.resize((256,256),Image.Resampling.LANCZOS)))
    export(directory,'globe-liquid',orb,(256,256),trim=False)
    # Geometry-only animation accents remain code-native.
    ticks=''.join(f'<path d="m61 7 3-3 3 3-3 3Zm3 4v3" transform="rotate({i*45} 64 64)"/>' for i in range(8))
    vector(directory,'runes','<g fill="none" stroke="#ffffff" stroke-width="1.3"><circle cx="64" cy="64" r="59" stroke-dasharray="34 12 2 12"/><circle cx="64" cy="64" r="56" stroke-dasharray="1 12"/>'+ticks+'</g>',128,128)
    # 0.12.1: a thin shelf line under a floating icon row (drawn stand-in for
    # the painted rail-groove master in assets/ai). Bright at the seal end,
    # fading outward; white, tinted with the class colour in game.
    vector(directory,'shelf','<defs><linearGradient id="f"><stop offset="0" stop-color="#fff" stop-opacity=".95"/>'
        '<stop offset=".7" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>'
        '<rect x="0" y="3" width="256" height="2" fill="url(#f)"/><rect x="0" y="1" width="256" height="6" fill="url(#f)" opacity=".18"/>',256,8)
    # 0.14.6: geometric globe accents (allowed as SVG): a glass highlight
    # over the liquid and a soft red danger ring for the low-health flash.
    vector(directory,'globe-shine','<defs><radialGradient id="g" cx=".38" cy=".3" r=".55">'
        '<stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".55" stop-color="#fff" stop-opacity=".08"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>'
        '<circle cx="64" cy="64" r="62" fill="url(#g)"/>'
        '<path d="M30 40a40 40 0 0 1 40-22" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="5" stroke-linecap="round"/>',128,128)
    # 0.14.9 (user: "hard to see with background"): a soft dark shade behind
    # the icon cluster between the globes in the Globes style.
    vector(directory,'globe-shade','<defs><radialGradient id="s" cx=".5" cy=".5" r=".5">'
        '<stop offset="0" stop-color="#08050e" stop-opacity=".72"/><stop offset=".6" stop-color="#08050e" stop-opacity=".5"/>'
        '<stop offset="1" stop-color="#08050e" stop-opacity="0"/></radialGradient></defs>'
        '<ellipse cx="256" cy="128" rx="256" ry="128" fill="url(#s)"/>',512,256)
    vector(directory,'globe-danger','<defs><radialGradient id="r" cx=".5" cy=".5" r=".5">'
        '<stop offset=".62" stop-color="#ff2a1a" stop-opacity="0"/><stop offset=".78" stop-color="#ff2a1a" stop-opacity=".85"/>'
        '<stop offset="1" stop-color="#ff2a1a" stop-opacity="0"/></radialGradient></defs>'
        '<circle cx="128" cy="128" r="128" fill="url(#r)"/>',256,256)
    vector(directory,'divider','<path d="M0 16h232l24-8 24 8h232m-280 0 24 8 24-8" stroke="#bb93df" stroke-width="1" fill="none"/>',512,32)
    # Small original geometric flow accent. Native FlipBook playback supplies
    # the clock; this SVG is a 480-frame, 32-column atlas with transparent gaps.
    for side,direction in (('left',1),('right',-1)):
        cells=[]
        for i in range(480):
            x,y=(i%32)*64,(i//32)*8
            phase=(i/480)*64*direction
            cells.append(f'<clipPath id="c{i}"><rect x="{x}" y="{y}" width="64" height="8"/></clipPath>')
            cells.append(f'<rect x="{x}" y="{y}" width="64" height="8" fill="white" fill-opacity=".7"/>')
            paths=''.join(f'<path d="M{x+k*32+phase-16:.3f} {y}l{8*direction} 4 {-8*direction} 4"/>' for k in range(-3,5))
            cells.append(f'<g clip-path="url(#c{i})" fill="none" stroke="white" stroke-opacity=".5" stroke-width="1">{paths}</g>')
        vector(directory,'resource-flow-'+side,''.join(cells),2048,128)
