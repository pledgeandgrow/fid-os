# page_seeds.py <HTML.SDS> <CSS.SDS>: pages and style sheets of every kind the
# browser reads, in the kernel's containers of seeds (kernel/fuzzer.fd: a
# length of four bytes, the highest first, and the bytes). The same each time.
import glob
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIECES = [
    '<p class="a">%s</p>', '<h2 id="h%d">Head</h2>', '<a href="#h%d">to it</a> <a href="S.HTM">s</a>',
    '<table><tr><td>a<td>b<tr><td>c</table>', '<img src="photo.jpg" alt="pic">', '<hr>',
    '<audio src="a.mp3" controls></audio>', '<ul><li>one<li>two</ul>',
    '<form action="/q"><input name="a%d" value="v"><input type="checkbox" name="b"><textarea name="c">tt</textarea>'
    '<select name="d"><option>1<option>2</select><input type=submit value=go></form>',
    '<button onclick="document.getElementById(\'x\').innerHTML=\'three %d\'">go</button>']
CSS = ['body{color:#123;margin:0 auto;display:flex;flex-wrap:wrap}@media (max-width:600px){.a>p#x{color:rgb(1,2,3)}}'
       ' h1,h2 .b{font-size:200%;border:1px solid red;grid-template-columns:1fr 2fr 30px}',
       '.a .b .c > .d{width:calc(100% - 20px);background:url(x.png) #fff;padding:1px 2px 3px 4px}/* c */'
       ' a:hover{text-decoration:underline}' * 8]


def page(i):
    r = random.Random(i)
    b = '<html><head><title>Page %d</title><style>p { color: #ff0000 } .a { background: #00ff00; border: 2px solid #0000ff }' \
        ' #x { font-weight: bold }</style></head><body>' % i
    for j in range(14):
        p = r.choice(PIECES)
        if '%s' in p:
            p = p % ' '.join(r.choice(['one', 'two', 'three', '&eacute;t&eacute;']) for _ in range(r.randint(3, 60)))
        elif '%d' in p:
            p = p % j
        b += p
    return b + '<p id="x">two</p><script>document.getElementById("x").innerHTML="ran"; console.log("said");</script></body></html>'


def container(path, items):
    with open(path, 'wb') as f:
        for x in items:
            f.write(struct.pack('>I', len(x)) + x)


def read(pattern):
    out = []
    for p in sorted(glob.glob(os.path.join(HERE, 'br', 'pages', pattern))):
        with open(p, 'rb') as f:
            out.append(f.read())
    return [x for x in out if len(x) < 30000]


container(sys.argv[1], [page(i).encode() for i in range(20)] + read('*.html'))
container(sys.argv[2], [c.encode() for c in CSS] + read('*.css'))
