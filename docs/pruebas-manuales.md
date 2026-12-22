# Pruebas manuales

Una lista para recorrer el juego a mano y confirmar que cada parte se siente bien,
no solo que funciona. Casi todo se prueba en el mundo de pruebas: crear un mundo
con la semilla `pruebas`. Lo que necesita un mundo normal lo dice.

Arrancar con `.venv/bin/python main.py`.

## 1. Menús y mundos

- [ ] El título muestra el panorama y el logo; las opciones cambian distancia, sensibilidad y FOV.
- [ ] La sensibilidad es una barra; en Controles → Key Binds se puede asignar otra tecla o botón a cada acción, y Reset Keys vuelve a las de siempre.
- [ ] En Pacífico no hay monstruos y la vida vuelve sola; en Difícil los golpes duelen más y el hambre puede matar.
- [ ] Cada volumen de Música y sonidos se oye al momento; con subtítulos se lee lo que suena y de qué lado.
- [ ] Gráficos rápidos dibujan las hojas opacas; el brillo, las partículas, la escala de la interfaz y los FPS máximos se notan al cambiarlos.
- [ ] Con el inventario abierto, un botón del mouse asignado a inventario, tirar o una casilla hace eso, y una tecla asignada a atacar hace clic en la casilla.
- [ ] Con Discord abierto, sin configurar nada, el perfil muestra el modo, el mundo, la dimensión y si está en pausa.
- [ ] Invertir el ratón, el salto automático y agacharse o correr en modo alternar funcionan.
- [ ] Lo que se tiene en la mano se ve grande y del mismo tamaño con cualquier FOV.
- [ ] Las barras de música y sonido cambian el volumen al instante, también con el juego en pausa.
- [ ] Al recibir un golpe la cámara se ladea un momento; al morir, el mundo sigue y la vista queda algo ladeada.
- [ ] Dentro del portal del Nether la vista se marea en espiral antes de viajar.
- [ ] Caminando con armadura, las piernas y los brazos no se salen de ella.
- [ ] Las aldeas nuevas tienen calles laterales, iglesia, herrería con cofre, biblioteca, granjas, puestos y jardines; se llega caminando a cada puerta.
- [ ] El cactus se ve cerrado, sin bordes transparentes, y pincha al tocarlo (medio corazón cada medio segundo).
- [ ] Crear un mundo con nombre y semilla; salir al título y volver a entrar: todo sigue igual.
- [ ] La semilla `pruebas` arma el mundo de pruebas en unos segundos, con el jugador junto a los cofres.
- [ ] Borrar un mundo desde la lista pide confirmación.
- [ ] Los menús desenfocan el panorama o el mundo; cada mundo jugado unos segundos tiene su imagen en la lista, y la búsqueda lo encuentra.

## 2. Moverse y construir

- [ ] Caminar, saltar, agacharse en un borde sin caer, correr, nadar y volar en creativo.
- [ ] Romper y poner bloques; las grietas avanzan según la herramienta.
- [ ] Las losas y escaleras se suben sin saltar; las vallas no se saltan.
- [ ] La escalera de mano de la torre se trepa; la plataforma se alcanza por la escalera de roble.
- [ ] Los pisos de distintos materiales (franja al sur) suenan distinto al caminar.
- [ ] Ver la mano y el objeto en primera persona: con la mano vacía, un bloque, la espada, el arco y la comida.

## 3. Inventario y fabricación

- [ ] Abrir los cofres dobles: todo objeto del juego está en alguno.
- [ ] Mover, partir y juntar pilas con clic izquierdo y derecho; nada se pierde ni se duplica.
- [ ] Fabricar en la mesa y en la cuadrícula de 2×2; el horno funde la arena.
- [ ] En creativo, las pestañas separan los objetos por tipo, la brújula busca por nombre (la `E` escribe, no cierra) y la casilla roja destruye.
- [ ] En supervivencia, la armadura de hierro baja el daño.

## 4. Luz, día y clima

- [ ] El sol sale y se pone con un resplandor solo de su lado; la noche es azulada y las antorchas iluminan.
- [ ] Las nubes se mueven despacio, se ven desde abajo y desde arriba, y no tapan la tierra desde abajo.
- [ ] Llueve, nieva en lugares fríos, y las tormentas tiran rayos.
- [ ] Dormir en la cama de noche pasa al día y fija dónde reaparecés.

## 5. Mobs

- [ ] Los animales de los corrales se mueven; la vaca da leche y la oveja lana.
- [ ] En la sala oscura (detrás de la puerta de hierro) aparecen monstruos.
- [ ] Domar un lobo con huesos: sigue, se sienta y pelea por vos.
- [ ] Mirar a los ojos a un Enderman lo enoja; la perla de Ender teletransporta.
- [ ] La araña de cueva pasa por huecos de un bloque y envenena (jaulas de las minas, en un mundo normal).

## 6. Granja y agua

- [ ] El trigo en todas sus etapas; el polvo de hueso lo hace crecer.
- [ ] Las cañas y los cactus crecen; los brotes dan árboles.
- [ ] El agua y la lava fluyen; juntas dan piedra u obsidiana.
- [ ] Pescar en el estanque; el bote navega y se rompe contra la orilla a toda velocidad.

## 7. Redstone y máquinas

- [ ] La palanca enciende la línea con el repetidor y abre la puerta de hierro.
- [ ] Los botones y las placas abren sus puertas; el reloj parpadea solo.
- [ ] Los pistones (normal y pegajoso) empujan y tiran con su palanca.
- [ ] El dispensador dispara flechas al apretar el botón.
- [ ] Los bloques musicales suenan, y el tocadiscos pasa los discos del cofre.
- [ ] La palanca de las vías enciende los raíles propulsores y las vagonetas dan la vuelta.
- [ ] La palanca del foso hace explotar el TNT.

## 8. Magia

- [ ] La mesa de encantar, entre las bibliotecas, ofrece encantamientos de nivel alto (empezás con 30 niveles).
- [ ] El soporte de pociones prepara pociones con lo del cofre de al lado.

## 9. El Nether

- [ ] El portal encendido lleva al Nether; volver deja junto al mismo portal.
- [ ] Ghasts, pigmen, cubos de magma y blazes; la fortaleza tiene verrugas y un spawner de blazes.

## 10. El End

- [ ] El portal del End del mundo de pruebas lleva a la isla.
- [ ] En un mundo normal: el ojo de Ender guía hasta una fortaleza; poner los ojos que faltan abre el portal.
- [ ] El dragón da vueltas, embiste y se cura con los cristales; romperlos le quita vida.
- [ ] Al morir deja el portal de salida y el huevo; el huevo salta al tocarlo.
- [ ] El portal de salida muestra los créditos y lleva a casa.

## 11. La versión de Minecraft

- [ ] Sin carpeta configurada, avisa en una ventana con el botón para elegir la carpeta de Minecraft.
- [ ] Una carpeta sin versiones, o con una versión sin sus sonidos, se rechaza diciendo por qué.
- [ ] Con varias versiones, pide elegir una; con una sola, arranca directamente. La próxima vez no pregunta.
- [ ] Los pasos, los mobs, las puertas, los bloques musicales y los discos suenan como en Minecraft.
- [ ] Al rato suena la música: la de creativo en creativo, la del Nether y la del End en cada uno.

## 12. Multijugador

Con dos ventanas en la misma PC (`127.0.0.1`) y después con dos PC en la misma red.

- [ ] `Esc` → Open to LAN abre el mundo; el chat y la pausa muestran la dirección para compartir.
- [ ] Multiplayer en el título lo muestra solo, como LAN World; una contraseña mala lo dice y deja corregirla.
- [ ] Add Server lo guarda por su dirección, con los jugadores y la señal; Edit, Delete y Direct Connection funcionan.
- [ ] Al romper o poner un bloque, el otro lo oye y ve las partículas; también oye los pasos. `Tab` muestra quiénes juegan.
- [ ] Se ve al otro moverse sin saltos, con su nombre, su armadura, lo que tiene en la mano, agachado y golpeando.
- [ ] Lo que uno pone o rompe lo ve el otro al momento; el agua, la arena y la redstone terminan igual en los dos.
- [ ] `T` abre el chat sin escribir la `t`; mientras se escribe, el jugador sigue cayendo o flotando.
- [ ] Un cofre con cosas no se puede romper, y al volver a jugar solo sigue con todo.
- [ ] Al salir el anfitrión, el otro vuelve al título con el motivo; el mundo guardó lo de los dos.
- [ ] Al cortar la red a mitad de partida, avisa en menos de un minuto y se puede volver a entrar.
- [ ] `--server` desde la terminal: entrar, construir, `Ctrl` + `C`, arrancarlo otra vez y encontrar todo.

## 13. Rendimiento

- [ ] Volar a distancia 8 por terreno nuevo sin tirones notables.
