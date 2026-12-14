"""Teleprompter transparente que sigue tu voz.

Mapa del paquete (de lo más puro a lo más concreto):

    core/      lógica sin Qt: guion, seguimiento de la voz.
    voice/     micrófono + Vosk (hilo propio), emite lo que oye.
    ui/        ventanas: cuadro del texto, barra de botones, panel, editor.
    desktop/   integración con el sistema: ocultar de grabaciones, KWin, órdenes --cmd.
    actions.py catálogo de acciones (botones, teclas y --cmd salen de aquí).
    config.py  ajustes del usuario (se guardan solos).
    status.py  estado de la sesión (no se guarda).
    application.py  une todo: aquí se decide qué hace cada acción.
    main.py    punto de entrada.
"""
