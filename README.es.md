# Rocola Casera

[English](README.md)

**Que tus invitados pongan la música.** Escanean un QR, buscan una canción en su celular y suena en la app de YouTube de
la tele. A todos les toca, y tú puedes saltar las malas.

**Descargar:** [Windows](https://github.com/Siequichh/rocola-casera/releases/latest/download/Rocola-Casera-Windows.exe) ·
[Mac con chip Apple](https://github.com/Siequichh/rocola-casera/releases/latest/download/Rocola-Casera-Mac-Apple-Silicon.zip) ·
[Mac con Intel](https://github.com/Siequichh/rocola-casera/releases/latest/download/Rocola-Casera-Mac-Intel.zip) ·
[Linux: desde el código](#desde-el-código)

![Panel: la canción que suena con su disco, la lista y el QR](docs/panel-es.png)

<p>
  <img src="docs/search-es.png" width="270" alt="Celular: resultados de la búsqueda">
  <img src="docs/turn-es.png" width="270" alt="Celular: faltan 2 para la tuya">
</p>

- **Los invitados no instalan nada:** ni app ni cuenta, solo la cámara y el navegador del celular.
- **Sin cables a la tele:** funciona con la app de YouTube que ya tienes en tu tele o TV box.
- **Por turnos:** si alguien pide tres seguidas, las de los demás entran en medio.
- **Tú controlas:** pausa, salta o quita canciones desde la computadora o tu celular.
- **Español e inglés:** cada celular lo ve en su idioma, o eliges uno para todos.

## Cómo empezar

Necesitas una tele o TV box con la app de YouTube, una computadora con Windows o Mac y todo en el mismo WiFi de la casa
(las redes de invitados suelen bloquear esto). No hay que instalar nada: lo que descargas es el programa completo.

1. **Abre el programa.** Tu panel se abre en el navegador. La primera vez, la computadora te preguntará algunas cosas:
   - *Windows protegió su PC*: clic en **Más información** y luego en **Ejecutar de todas formas**.
   - *Firewall de Windows*: clic en **Permitir**. Si no, los celulares no podrán entrar.
   - *Mac dice que no se puede abrir*: entra a Configuración del Sistema > Privacidad y seguridad y elige **Abrir de
     todos modos**.

   El primer aviso y el último salen porque la app no tiene un certificado pagado. Si prefieres no confiar en ella, el
   código está aquí y puedes [usarla desde el código](#desde-el-código).
2. **Vincula tu tele.** Abre YouTube en la tele, entra a Configuración > **Vincular con código de TV** y escribe el
   código en el panel. Se hace una sola vez.
3. **Muestra el QR.** Lo escanean de tu pantalla o de la hoja impresa.

![Panel pidiendo el código de la tele](docs/connect-es.png)

Deja la computadora enchufada y sin cerrar la tapa. Al terminar la fiesta, elige **Apagar Rocola Casera** en el panel.
Cerrar el navegador no la apaga; si abres el programa otra vez, vuelve el panel.

## Noche de karaoke

Diles que agreguen "karaoke" a su búsqueda, por ejemplo `la flor de la canela karaoke`. La letra sale en la tele y la
lista le dice a cada uno cuántas faltan para la suya. Si quieres que sea de una en una, pon "Canciones en espera por
persona" en 1. Solo pone los videos: no maneja micrófonos ni da puntaje.

## Si alguien pone una canción mala

- **Desde la computadora:** "Saltar a la que sigue" en el panel.
- **Desde tu celular:** en el panel abre "Controlar desde mi celular" y escanea ese QR. Se abre el mismo panel, y con
  el enlace "Panel" vuelves a él desde la página de pedir canciones. No lo compartas: quien lo tenga controla todo.

## Ajustes

<img src="docs/settings-es.png" width="300" align="right" alt="Ajustes: nombre de la reunión, nombre de la tele, idioma, canciones por persona y duración">

- **Nombre de la reunión:** lo ven los invitados y sale en la hoja.
- **Cómo le dicen a la tele:** por ejemplo "la tele de la sala".
- **Idioma:** español, inglés o el de cada celular. También puedes cambiarlo arriba en el panel.
- **Canciones en espera por persona:** empieza en 3.
- **Minutos máximos por canción:** los videos más largos no salen en la búsqueda. Empieza en 12.

Para usar otra tele o quitar la que vinculaste, elige **Cambiar de tele** arriba en el panel.

<br clear="right">

## La hoja con el QR

<img src="docs/sheet-es.png" width="230" align="right" alt="Hoja para imprimir con el QR">

Elige **Imprimir la hoja con el QR** en el panel. Entra en una página A4.

El QR lleva la dirección de la computadora (por ejemplo `192.168.1.20`). Si cambia, la hoja deja de servir, así que
resérvala antes en tu router ("reserva DHCP").

<br clear="right">

## Si algo falla

- **El celular no abre la página:** que esté en el WiFi de la casa y no con datos. En Windows, revisa que el firewall
  permita Rocola Casera.
- **El panel sigue buscando la tele:** abre YouTube en la tele. La lista queda guardada.
- **La búsqueda dejó de funcionar:** YouTube cambió algo. Descarga la última versión.

## Desde el código

Necesitas [Python 3.12 o más nuevo](https://www.python.org/downloads/). En Windows, doble clic en `run.cmd`. En Linux o Mac:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python server.py

El [README en inglés](README.md) tiene además la parte de seguridad y la de desarrollo.

Usa un protocolo no oficial de YouTube, gracias a [pyytlounge](https://github.com/FabioGNR/pyytlounge), y puede dejar de
funcionar si lo cambian. No bloquea anuncios. Este proyecto no tiene relación con YouTube ni con Google.
Las canciones y carátulas de las capturas son inventadas. Licencia [GPL-3.0](LICENSE).
