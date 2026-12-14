// Script de KWin que carga el teleprompter al arrancar (solo en KDE Plasma), desde
// app/desktop/kwin.py. Los títulos deben coincidir con app/constants.py.
//
// El cuadro del texto deja pasar el ratón y no puede saber si el cursor está encima;
// KWin sí. Cuando el cursor entra en el cuadro o en la barra de botones, se le da el
// foco a la barra (que atiende las flechas); al salir, se devuelve el foco a la ventana
// que lo tenía (Canva, VS Code…), así sus atajos de teclado siguen funcionando.

const OVERLAY = "Teleprompter";
const BAR = "Teleprompter · botones";

let previous = null;
let inside = false;

function teleprompterWindows() {
    return workspace.windowList().filter(w => w.caption === OVERLAY || w.caption === BAR);
}

function contains(g, p) {
    return p.x >= g.x && p.x < g.x + g.width && p.y >= g.y && p.y < g.y + g.height;
}

function onCursorMoved() {
    const wins = teleprompterWindows();
    const p = workspace.cursorPos;
    const over = wins.some(w => !w.minimized && contains(w.frameGeometry, p));
    if (over === inside) {
        return;
    }
    inside = over;
    const bar = wins.find(w => w.caption === BAR);
    if (!bar) {
        return; // barra oculta: no hay a quién dar el foco
    }
    const active = workspace.activeWindow;
    if (over) {
        if (active && wins.indexOf(active) < 0) {
            previous = active;
        }
        workspace.activeWindow = bar;
    } else if (active && wins.indexOf(active) >= 0 && previous
               && workspace.windowList().indexOf(previous) >= 0) {
        workspace.activeWindow = previous;
    }
}

workspace.cursorPosChanged.connect(onCursorMoved);
