# yt-dump

*[Read in English](README.md)*

Descarga canales de YouTube completos: metadatos, vídeos, miniaturas, subtítulos y comentarios. Reanudable y paralelizado.

## Por qué existe este proyecto

La Filmoteca Maldita es un canal de YouTube de Fernando "El Feo", divulgador burgalés con años de análisis de cine de género y de culto. Según su propia defensa, su trabajo ha sido usado como material docente en universidades como la UNAM, la Universidad de Buenos Aires o la Universidad de Medellín.

El 29 de septiembre de 2021, cinco agentes antidisturbios irrumpieron en su domicilio con orden de incautar sus discos duros; finalmente no se los llevaron al comprobar que colaboraba con la investigación. El detonante era Zoowoman, su otra plataforma: un repositorio sin ánimo de lucro --sin publicidad, sin suscripción, sin modelo de negocio-- de cine descatalogado, hoy clausurado.

La acusación, encabezada por EGEDA (entidad que preside Enrique Cerezo desde 1998), pide dos años y medio de prisión, una indemnización de entre 850.000 y 870.000 euros y el cierre de todos sus canales y cuentas. Se apoya en la reforma del Código Penal de 2015, que sustituyó el "ánimo de lucro" por el "beneficio económico directo o indirecto": la teoría es que, aunque Zoowoman no generara dinero, atraía audiencia al canal de YouTube de El Feo, y de ahí obtenía un beneficio indirecto penalmente relevante. La investigación cifró ese supuesto lucro en 12.000 euros -- cantidad que El Feo explicó que equivale a sus ingresos totales como creador durante sus primeros cuatro años de actividad. Conviene señalar el contexto empresarial: Enrique Cerezo es propietario de Video Mercury Films, distribuidora con más de 7.000 títulos que, según la prensa especializada, concentra entre el 70% y el 80% del cine español. Es también impulsor de FlixOlé, plataforma de streaming de pago operativa desde finales de 2017. Según reporta Xataka, el catálogo de FlixOlé coincide en buena parte con el que Zoowoman difundía gratis. El resultado es el que es: un cinéfilo que durante años rescató y compartió películas descatalogadas --películas que nadie estaba distribuyendo comercialmente-- se enfrenta a dos años y medio de cárcel y a la ruina económica, mientras el patrimonio que él preservaba por amor al cine se comercializa en una plataforma de pago vinculada a quien preside la entidad que lo acusa.

El juicio oral se celebró el 9 de abril de 2026 en Burgos; a día de hoy la sentencia sigue pendiente. Si el canal desaparece --por condena, presión judicial o simple agotamiento--, miles de horas de divulgación cultural quedarían perdidas para siempre. yt-dump existe para que eso no ocurra: descarga los vídeos y también archiva los comentarios y los chats en directo de directos y premieres, que en un canal como este forman un registro colectivo de debates, referencias y experiencias personales tan valioso como el propio material.

## Estructura de salida

Cada vídeo se guarda en su propio directorio:

```
dump/<canal>/
  channel.json
  2024-01-15 - Título del Vídeo [abc123]/
    video.mkv
    metadata.json
    video.jpg
    video.comments.json   (opcional, con --comments)
```

Los subtítulos se incrustan en el MKV como pistas.

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) instalado a nivel de sistema
- [ffmpeg](https://ffmpeg.org/) (lo usa yt-dlp para mezclar/remuxear)

## Instalación

```sh
git clone <repo-url> && cd yt-dump
uv sync
```

## Uso

```sh
# Descargar un canal entero
uv run python main.py https://www.youtube.com/@ChannelName

# Solo los 5 vídeos más recientes
uv run python main.py https://www.youtube.com/@ChannelName --limit 5

# Solo metadatos (sin descargar vídeos)
uv run python main.py https://www.youtube.com/@ChannelName --metadata-only

# Metadatos + hilos de comentarios completos
uv run python main.py https://www.youtube.com/@ChannelName --metadata-only --comments

# Refrescar metadatos y comentarios (ej. para recoger contadores actualizados)
uv run python main.py https://www.youtube.com/@ChannelName --metadata-only --comments --refresh

# Reanudar una ejecución interrumpida
uv run python main.py https://www.youtube.com/@ChannelName
```

## Opciones

Ejecuta `python main.py --help` para la lista completa. Resumen:

**General**

| Flag | Descripción | Por defecto |
|---|---|---|
| `--output-dir DIR` | Directorio de salida | `dump/<canal>` |
| `--limit N` | Procesar solo los N vídeos más recientes | |
| `--workers N` | Descargas paralelas de metadatos y comentarios | `4` |

**Pipeline** -- qué pasos se ejecutan (mutuamente excluyentes):

| Flag | Descripción |
|---|---|
| `--metadata-only` | Ejecutar listado + metadatos (+ comentarios si `--comments`); omitir descarga de vídeos |
| `--download-only` | Ejecutar listado + descarga de vídeos; omitir metadatos y comentarios |

**Datos** -- qué recopilar por vídeo:

| Flag | Descripción | Por defecto |
|---|---|---|
| `--comments` | Descargar hilos completos de comentarios en `video.comments.json` (lento, opt-in) | off |
| `--auto-subs LANGS` | Descargar también subtítulos autogenerados (ej. `es,en` o `all`) | off |

**Caché** -- control de re-descarga:

| Flag | Descripción |
|---|---|
| `--refresh` | Re-descargar datos mutables (metadatos + comentarios); no toca los archivos de vídeo |
| `--redownload-videos` | Re-descargar MKVs aunque existan (usar si los archivos están corruptos) |

**Autenticación** -- para vídeos con restricción de edad o privados:

| Flag | Descripción |
|---|---|
| `--cookies-from-browser BROWSER` | Extraer cookies del navegador (ej. `firefox`, `chrome`) |
| `--cookies-file FILE` | Archivo de cookies en formato Netscape |

## Verificar descargas

Después de descargar, puedes comprobar si hay archivos MKV corruptos:

```sh
uv run python verify.py dump/<canal>
```

Esto decodifica completamente cada MKV con ffmpeg e informa de cualquier error.
