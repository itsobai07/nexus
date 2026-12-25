const $=id=>document.getElementById(id)
const shapes={
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
 pulse:'M1 12h6l4-9 4 18 3-9h5',arrow:'M5 19 19 5M6 5h13v13',
 settings:'M3 6h4m4 0h10M3 12h11m4 0h3M3 18h4m4 0h10 M7 4h4v4H7z M14 10h4v4h-4z M7 16h4v4H7z',
 terminal:'M3 5l7 7-7 7m10 0h8',globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
 chip:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 ram:'M2 6h20v11H2zM6 10v3m4-3v3m4-3v3m4-3v3M5 17v2m5-2v2m4-2v2m5-2v2',
 disk:'M2 13h20v7H2zM2 13l4-9h12l4 9m-5 3.5h1',
 net:'M2 8q10-9 20 0M5 12q7-7 14 0M8 16q4-4 8 0M12 20h.1',
 pause:'M8 5v14m8-14v14',play:'M6 4l13 8-13 8z',
 folder:'M2 19V5h8l2 3h10v11z M2 10h20',download:'M12 2v13m-5-5 5 5 5-5M4 16v5h16v-5',
 edit:'M4 20l5-1L21 7l-4-4L5 15z M14 6l4 4',lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 15v2',
 link:'M10 8l4-4a5 5 0 0 1 7 7l-4 4m-3 1-4 4a5 5 0 0 1-7-7l4-4m1 8L16 8',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0zM5 10v2a7 7 0 0 0 14 0v-2m-7 9v3',
 send:'M12 20V4m-7 7 7-7 7 7',dots:'M4 12h1m6 0h1m6 0h1',expand:'M4 10V4h6M14 4h6v6m0 4v6h-6m-4 0H4v-6',
 stop:'M4 4h16v16H4z',screen:'M2 4h20v13H2zM12 17v4m-5 0h10',
 wave:'M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4'}
function icon(k){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+(shapes[k]||shapes.grid)+'"/></svg>'}
document.querySelectorAll('[data-icon]').forEach(x=>x.insertAdjacentHTML('afterbegin',icon(x.dataset.icon)))
