'use strict'
// The sphere of the capsule: the same glass and wing as the Talaria page in Hermes, drawn by the graphics card.
/* eslint-disable */
const GLASS = `precision highp float;uniform float t,e,s;uniform vec3 deep,mid,sky,lil,ice;uniform sampler2D tex;
float h(vec2 p){p=fract(p*vec2(127.1,311.7));p+=dot(p,p+34.5);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fb(vec2 p){return .72*n(p)+.28*n(p*1.9+7.);}
vec3 wing(vec2 q){vec3 r;for(int i=0;i<3;i++){float k=float(i)*1.2;float a=.16*sin(t*1.7+k*.67)*(.8+e*1.2);float C=cos(a),S=sin(a);vec2 o=vec2(-.5,-.42);vec2 v=mat2(C,S,-S,C)*(q-o)+o;vec3 x=texture2D(tex,clamp(v*.5+.5,0.,1.)).rgb;if(i==0)r.r=x.r;else if(i==1)r.g=x.g;else r.b=x.b;}return r;}
void main(){vec2 p=(gl_FragCoord.xy/s*2.-1.)*1.5;float ang=atan(p.y,p.x);
float R=.98+.04*sin(t*1.7)+e*(.11+.012*sin(ang*3.+t*2.4)+.008*sin(ang*5.-t*2.));vec2 u=p/R;float r=length(u);
float px=3./s;float inside=1.-smoothstep(1.-px*1.2,1.+px*.4,r);float z=sqrt(max(0.,1.-r*r));vec2 q=u*(.72+.28*(1.-z));
vec2 f=vec2(fb(q*.95+vec2(t*.16,2.)),fb(q*.95+vec2(5.,-t*.14)));float m=fb(q*.8+f*1.1+t*.05);
vec3 c=mix(deep,mid,smoothstep(.02,.98,m*.75+.16+.34*u.y-.12*u.x));
c=mix(c,lil,.5*smoothstep(.40,.85,f.y));c=mix(c,sky,.5*smoothstep(.42,.85,f.x)*(.5+.5*u.y));c*=.70+.38*z;
vec2 k=q*1.12+(f-.5)*.07;vec3 sh=wing(k+vec2(-.055,.085));c=mix(c,deep*.55,.5*clamp(sh.r+sh.g+sh.b,0.,1.));
vec3 w=wing(k);float lit=.93+.12*sin(t*.8-q.x*2.4+q.y*1.2);float a=clamp((w.r*1.1+w.g+w.b*.94)*lit,0.,1.);
vec3 body=mix(mix(sky,mid,.12),ice,smoothstep(-.75,.45,q.x*.75+q.y*.75+.15+e*.25));c=mix(c,body,a*(.90+.08*e));
float fr=pow(1.-z,2.6);c+=mix(sky,vec3(1.),.25)*fr*(.30+.75*smoothstep(-.35,1.,u.y*.9-u.x*.35));c+=lil*fr*.35*smoothstep(0.,1.,-u.y);
vec2 l=(u-vec2(-.40,.62))*mat2(.83,.56,-.56,.83);c+=.42*exp(-dot(l*vec2(2.6,7.),l*vec2(2.6,7.)));
float g=exp(-max(r-1.,0.)*5.2)*(.36+.12*sin(t*1.7)+e*.45)*(1.-smoothstep(1.05,1.30,r));
gl_FragColor=vec4(mix(mid*1.2*g,c,inside),mix(g,1.,inside));}`
const WING = ['M3.5 18.5C3.5 9.5 10.5 3.5 21.5 2.5 20.8 9.5 14 14.2 3.5 18.5Z', 'M6.8 19C11.5 17.2 16.5 14.8 20.3 10.8 20 15.8 14.5 19.4 6.8 19Z', 'M9.8 21C13.5 20.9 16.8 19.8 19 17.2 17.9 21.4 13.6 22.8 9.8 21Z']
const SPEED = { acting: 2, connecting: 2, speaking: 1.7, listening: 1.05, confirm: 0.8 }
const BLUE = '#3b82f6'   // Talaria's own colour when the user chose none

function rgb(angle, saturation, light) {
  const a = saturation * Math.min(light, 1 - light)
  return [0, 8, 4].map(n => {
    const k = (((n + angle / 30) % 12) + 12) % 12
    return light - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))
  })
}

/** A #rrggbb colour as hue (degrees) and saturation. */
function hueOf (hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '')) || /^#?([0-9a-f]{6})$/i.exec(BLUE)
  const n = parseInt(m[1], 16)
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(v => v / 255)
  const top = Math.max(r, g, b)
  const span = top - Math.min(r, g, b)
  const angle = !span ? 0 : top === r ? ((g - b) / span) % 6 : top === g ? (b - r) / span + 2 : (r - g) / span + 4
  const light = top - span / 2
  return [angle * 60, span ? Math.min(1, (span / (1 - Math.abs(2 * light - 1) || 1)) * 1.4) : 0]
}

function palette (hex, tone) {
  const [angle, s] = tone === 'warn' ? [16, 1] : hueOf(hex)
  const k = tone === 'off' ? s * 0.12 : s
  const turn = tone === 'warn' ? -1 : 1
  return { deep: rgb(angle + 4 * turn, 0.77 * k, 0.15), mid: rgb(angle, 0.72 * k, 0.47), sky: rgb(angle - 14 * turn, k, 0.7), lil: rgb(angle + 22 * turn, k, 0.73), ice: rgb(angle - 14 * turn, k, 0.93) }
}

function glass(canvas) {
  const gl = canvas.getContext('webgl', { premultipliedAlpha: true, antialias: false })
  if (!gl) return null
  const program = gl.createProgram()
  for (const [kind, source] of [[gl.VERTEX_SHADER, 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'], [gl.FRAGMENT_SHADER, GLASS]]) {
    const shader = gl.createShader(kind)
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null
  gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  const corner = gl.getAttribLocation(program, 'a')
  gl.enableVertexAttribArray(corner)
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0)
  // One colour channel per feather, so that each one can move by itself.
  const art = Object.assign(document.createElement('canvas'), { width: 1024, height: 1024 })
  const ink = art.getContext('2d')
  ink.fillRect(0, 0, 1024, 1024)
  ink.globalCompositeOperation = 'lighter'
  ink.setTransform(30.4, 0, 0, 30.4, 512 - 12.4 * 30.4, 512 - 12.6 * 30.4)
  WING.forEach((feather, index) => {
    ink.fillStyle = ['#f00', '#0f0', '#00f'][index]
    for (const [alpha, blur] of [[0.85, 0.9], [0.18, 40]]) {
      ink.globalAlpha = alpha
      ink.filter = `blur(${blur}px)`
      ink.fill(new Path2D(feather))
    }
  })
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true)
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, art)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
  const at = Object.fromEntries(['t', 'e', 's', 'deep', 'mid', 'sky', 'lil', 'ice'].map(name => [name, gl.getUniformLocation(program, name)]))
  return (time, energy, colours) => {
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform1f(at.t, time)
    gl.uniform1f(at.e, energy)
    gl.uniform1f(at.s, canvas.width)
    for (const name in colours) gl.uniform3fv(at[name], colours[name])
    gl.clearColor(0, 0, 0, 0)
    gl.clear(gl.COLOR_BUFFER_BIT)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
}


/** Animates the sphere on `canvas`; `now()` gives { mode, tone, color, level } each frame. It stops with the capsule
 * hidden: call what this returns when it is shown again. */
function animate (canvas, now) {
  let draw = glass(canvas)
  if (!draw) return false
  let last = 0
  let phase = 3
  let energy = 0
  let colours = null
  let awake = false
  const still = matchMedia('(prefers-reduced-motion:reduce)')
  const wake = () => {
    if (!awake) requestAnimationFrame(step)
    awake = true
  }
  const step = time => {
    const shown = awake = document.body.hasAttribute('data-shown')
    if (shown) requestAnimationFrame(step)
    const elapsed = last ? Math.min(0.1, (time - last) / 1000) : 0
    last = shown ? time : 0
    const { mode, tone, color, level } = now()
    const wanted = palette(color, tone)
    const share = colours && shown && !still.matches ? Math.min(1, elapsed * 5) : 1
    colours = Object.fromEntries(Object.entries(wanted).map(([name, to]) => [name, to.map((v, i) => (colours ? colours[name][i] + (v - colours[name][i]) * share : v))]))
    if (!still.matches) phase += elapsed * (SPEED[mode] || 0.7)
    let pulse = still.matches ? 0 : mode === 'speaking' ? 0.35 + 0.5 * Math.abs(Math.sin(time / 170) * Math.sin(time / 410)) : mode === 'listening' ? 0.14 + 0.12 * Math.sin(time / 520) : 0
    if (!still.matches && level > 0.01) pulse = Math.max(pulse, Math.min(0.9, level * 5))  // it moves with the voices
    energy = shown ? energy + (pulse - energy) * Math.min(1, elapsed * 8) : 0
    draw(phase, energy, colours)
  }
  canvas.addEventListener('webglcontextlost', event => event.preventDefault())  // the card gives it back later
  canvas.addEventListener('webglcontextrestored', () => { draw = glass(canvas) || draw })
  wake()
  return wake
}

window.TalariaOrb = { animate, WING }
