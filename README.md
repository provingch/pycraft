# Minecraft en Python (pyglet)

Juego tipo voxel/Minecraft hecho con Python + pyglet 1.x.

## Ejecutar

Se recomienda usar un entorno virtual para no instalar nada en el sistema:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

## Controles

- `WASD`: moverse
- `Espacio`: saltar
- `Shift`: sprint
- `Tab`: modo vuelo
- `V`: desbloquear/bloquear mouse
- `1`-`4`: seleccionar bloque del inventario
- `Escape`: menú (reanudar, distancia de renderizado, sprint, bloque, salir)
- Clic izquierdo: romper bloque
- Clic derecho: colocar bloque

## Texturas

- `texture.png`: textura original del proyecto.
- `texture_hiper.jpeg`: textura alternativa.

Para usar la textura alternativa, cambiá `TEXTURE_PATH` en `main.py`:

```python
TEXTURE_PATH = 'texture_hiper.jpeg'
```
