export function Landscape() {
  return (
    <svg className="landscape" aria-hidden="true" viewBox="0 0 550 300" fill="none">
      <defs>
        <linearGradient id="sky" x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="#b3e2d3" />
          <stop offset=".75" stopColor="#fff2c9" />
        </linearGradient>
        <linearGradient id="haze">
          <stop stopColor="#e2f3e9" />
          <stop offset=".45" stopColor="#e2f3e9" stopOpacity="0" />
        </linearGradient>
        <path id="leaf" d="M0 0Q-27-55 0-105Q25-52 0 0" />
        <g id="palm">
          <use href="#leaf" transform="rotate(-76) scale(.65 .98)" />
          <use href="#leaf" transform="rotate(-48) scale(.6 1.2)" />
          <use href="#leaf" transform="rotate(-20) scale(.6 .94)" />
          <use href="#leaf" transform="rotate(8) scale(.57 1.2)" />
          <use href="#leaf" transform="rotate(34) scale(.6 1.1)" />
          <use href="#leaf" transform="rotate(68) scale(.63 1.15)" />
        </g>
      </defs>
      <path fill="url(#sky)" d="M0 0h550v300H0z" />
      <circle cx="310" cy="139" r="75" fill="#ffefae" />
      <circle cx="310" cy="139" r="62" fill="#ffce70" />
      <path fill="#fff9dc" d="M99 105q9-12 35-12 13-25 42-11 32-37 64 6 47-1 54 17zM361 64q9-10 25-9 15-21 31-9 32-12 43 8 22-3 35 10z" />
      <path fill="#91cdb6" d="M0 206 146 147q25-20 53-3l70 35 49-24 39-33 27-8 36-25 130 61v150H0z" />
      <path fill="#63b59d" d="m0 213 66-28 50-12 29-13q24-10 49 7l100 37 65-29 80-55 43-8 68-58v246H0z" />
      <path fill="#339686" d="M0 190q64-47 160 9l199 45 93-67 98-17v140H0z" />
      <path fill="#a0d6bf" d="M217 215q70-14 149-12l-36 8 58 8-73 16z" />
      <path fill="#fce7ac" d="m269 213 41-3 19 3zm29 6 32-2 6 2z" />
      <path fill="#197364" d="M550 120q-16-4-27 14-15-5-26 15-35-1-47 24-30-1-48 21-31-5-58 20-20 8-58 15L0 282v18h550z" />
      <path fill="#125e54" d="M0 210q98-45 248 12t302 39v39H0z" />
      <path fill="#0a493f" d="M177 300q57-29 124-30 105-13 249-68v98z" />
      <use href="#palm" fill="#26826a" transform="translate(425 283) rotate(-26) scale(.68)" />
      <use href="#palm" fill="#0e5346" transform="translate(532 241) rotate(18) scale(1.18)" />
      <use href="#palm" fill="#0a4139" transform="translate(520 330) rotate(-33) scale(1.2)" />
      <use href="#palm" fill="#0d554c" transform="translate(240 312) rotate(24) scale(.65)" />
      <path stroke="#245e56" strokeWidth="3.3" strokeLinecap="round" d="M268 66q14 1 20 12 0-11 13-18m-67-7q10 1 14 8 2-8 10-11m87 44q9 0 13 7 1-7 10-10" />
      <path fill="url(#haze)" d="M0 0h550v300H0z" />
    </svg>
  )
}
