"""
Mapa de Colombia: embalses del SIN, plantas a filo de agua y ríos que los alimentan.

Fuentes geográficas (se descargan la primera vez a ./datos_geo):
  - Límites: Natural Earth 1:10m (admin 0 y admin 1).
  - Red hídrica: HydroRIVERS v1.0, Sudamérica (Lehner y Grill, 2013).

Método de trayectorias:
  Cada río se ubica en su punto de captación o de llegada al embalse (coordenadas
  aproximadas, ver COORD_RIOS), se ajusta al tramo de HydroRIVERS más cercano con
  área aferente mínima y se recorre aguas arriba siguiendo, en cada confluencia,
  el tributario de mayor área aferente (cauce principal) hasta la cabecera.
  Los desvíos (trasvases) se dibujan como línea punteada captación -> embalse.

Nota: las coordenadas son aproximadas (precisión del orden de kilómetros) y deben
validarse contra la cartografía oficial (XM / IGAC / SIAC) antes de uso formal.
"""

from collections import defaultdict
import warnings
from pathlib import Path
import zipfile

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from matplotlib.lines import Line2D
from shapely.geometry import Point

# ---------------------------------------------------------------------------
# 1. Datos de entrada
# ---------------------------------------------------------------------------
hidro = np.array([
    ('ALBG', 'ALBAN', 'NORMAL', 'ALTOANCH', 'ALTOANCHICAYA', 'VALLE', 'ALTOANCH', 'ALTOANCHICAYA'),
    ('ALBG', 'ALBAN', 'NORMAL', 'ALTOANCH', 'ALTOANCHICAYA', 'VALLE', 'BAJOANCH', 'DIGUA'),
    ('QUI1', 'EL QUIMBO', 'NORMAL', 'ELQUIMBO', 'EL QUIMBO', 'CENTRO', 'QUIMMAGD', 'EL QUIMBO'),
    ('CHBG', 'BETANIA', 'NORMAL', 'BETANIA', 'BETANIA', 'CENTRO', 'BETAMAG1', 'BETANIA CP'),
    ('CLMG', 'CALIMA', 'NORMAL', 'CALIMA1', 'CALIMA1', 'VALLE', 'CAL1CALM', 'CALIMA'),
    ('CHVR', 'CHIVOR', 'NORMAL', 'ESMERALD', 'ESMERALDA', 'ORIENTE', 'ESMEBATA', 'BATA'),
    ('CHVR', 'CHIVOR', 'NORMAL', 'ESMERALD', 'ESMERALDA', 'ORIENTE', 'DESVCHIV', 'DESV. CHIVOR'),
    ('GTPE', 'GUATAPE', 'NORMAL', 'PENOL', 'PENOL', 'ANTIOQUIA', 'PENONARE', 'NARE CP'),
    ('GTRG', 'GUATRON', 'NORMAL', 'TRONERAS', 'TRONERAS', 'ANTIOQUIA', 'DESVIEPM', 'DESV. EEPPM (NEC,PAJ,DOL)'),
    ('GTRG', 'GUATRON', 'NORMAL', 'TRONERAS', 'TRONERAS', 'ANTIOQUIA', 'BOCATENC', 'CONCEPCION'),
    ('GTRG', 'GUATRON', 'NORMAL', 'TRONERAS', 'TRONERAS', 'ANTIOQUIA', 'TRONGUAD', 'GUADALUPE'),
    ('GTRG', 'GUATRON', 'NORMAL', 'MIRAFLOR', 'MIRAFLORES', 'ANTIOQUIA', 'MIRFTENC', 'TENCHE'),
    ('GVIO', 'GUAVIO', 'NORMAL', 'GUAVIO', 'GUAVIO', 'ORIENTE', 'GUAVGUAV', 'GUAVIO'),
    ('GVIO', 'GUAVIO', 'NORMAL', 'GUAVIO', 'GUAVIO', 'ORIENTE', 'DESVBATA', 'DESV. BATATAS'),
    ('GVIO', 'GUAVIO', 'NORMAL', 'GUAVIO', 'GUAVIO', 'ORIENTE', 'DESVCHIV', 'DESV. CHIVOR'),
    ('PES1', 'ITUANGO', 'NORMAL', 'ITUANGO', 'ITUANGO', 'ANTIOQUIA', 'ITUACAUC', 'ITUANGO'),
    ('JAGS', 'JAGUAS', 'NORMAL', 'SANLOREN', 'SAN LORENZO', 'ANTIOQUIA', 'SLORNARE', 'A. SAN LORENZO'),
    ('LTSJ', 'LA TASAJERA', 'NORMAL', 'RIOGRAN2', 'RIOGRANDE2', 'ANTIOQUIA', 'RGR2RGRD', 'GRANDE'),
    ('HMLG', 'MIEL I', 'NORMAL', 'MIEL1', 'AMANI', 'CALDAS', 'PTEHMIEL', 'MIEL I'),
    ('HMLG', 'MIEL I', 'NORMAL', 'MIEL1', 'AMANI', 'CALDAS', 'DESVGUAR', 'DESV. GUARINO'),
    ('HMLG', 'MIEL I', 'NORMAL', 'MIEL1', 'AMANI', 'CALDAS', 'DESVMANS', 'DESV. MANSO'),
    ('PGUG', 'PAGUA', 'NORMAL', 'AGREGADO', 'AGREGADO BOGOTA', 'CENTRO', 'ALICBOGO', 'BOGOTA N.R.'),
    ('PGUG', 'PAGUA', 'NORMAL', 'CHUZA', 'CHUZA', 'ORIENTE', 'EMBACHUZ', 'CHUZA'),
    ('PLYS', 'PLAYAS', 'NORMAL', 'PLAYAS', 'PLAYAS', 'ANTIOQUIA', 'TRONGUAD', 'GUADALUPE'),
    ('PRC2', 'PORCE II', 'NORMAL', 'PORCE2', 'PORCE II', 'ANTIOQUIA', 'PP-2POR1', 'PORCE2 CP'),
    ('PRC3', 'PORCE III', 'NORMAL', 'PORCE3', 'PORCE III', 'ANTIOQUIA', 'PP-3PORC', 'PORCE III'),
    ('PRDO', 'PRADO', 'NORMAL', 'PRADO', 'PRADO', 'CENTRO', 'EMBAPRAD', 'PRADO'),
    ('SLVJ', 'SALVAJINA', 'NORMAL', 'SALVAJIN', 'SALVAJINA', 'VALLE', 'SALVCAUC', 'CAUCA SALVAJINA'),
    ('SNCR', 'SAN CARLOS', 'NORMAL', 'PUNCHINA', 'PUNCHINA', 'ANTIOQUIA', 'PUNCGUAT', 'SAN CARLOS'),
    ('SOG1', 'SOGAMOSO', 'NORMAL', 'SOGAMOSO', 'TOPOCORO', 'CENTRO', 'SOGASOGA', 'SOGAMOSO'),
    ('URA1', 'URRA', 'NORMAL', 'URRA1', 'URRA1', 'CARIBE', 'URR1SINU', 'SINU URRA'),
    ('MOY1', 'AMOYA LA ESPERANZA', 'FILO DE AGUA', np.nan, np.nan, 'CENTRO', 'AMOYAMOY', 'AMOYA'),
    ('CLL1', 'CARLOS LLERAS', 'FILO DE AGUA', np.nan, np.nan, 'ANTIOQUIA', 'CLLRPORC', 'CARLOS LLERAS'),
    ('CUC1', 'CUCUANA', 'FILO DE AGUA', np.nan, np.nan, 'CENTRO', 'CUCUCUCU', 'CUCUANA'),
    ('CUC1', 'CUCUANA', 'FILO DE AGUA', np.nan, np.nan, 'CENTRO', 'DESVSMAR', 'DESV. SAN MARCOS'),
    ('DVS1', 'DARIO VALENCIA SAMPER', 'FILO DE AGUA', np.nan, np.nan, 'CENTRO', 'ALICBOGO', 'BOGOTA N.R.'),
    ('2QEK', 'SALTO II', 'FILO DE AGUA', np.nan, np.nan, 'CENTRO', 'ALICBOGO', 'BOGOTA N.R.'),
    ('HMIN', 'ESCUELA DE MINAS', 'FILO DE AGUA', np.nan, np.nan, 'ANTIOQUIA', 'ESCMNEGR', 'ESCUELA DE MINAS'),
    ('ESMR', 'ESMERALDA', 'FILO DE AGUA', np.nan, np.nan, 'CALDAS', 'CAMECAMP', 'CAMPOALEGRE'),
    ('ESMR', 'ESMERALDA', 'FILO DE AGUA', np.nan, np.nan, 'CALDAS', 'CAMECHIN', 'CHINCHINA'),
    ('ESMR', 'ESMERALDA', 'FILO DE AGUA', np.nan, np.nan, 'CALDAS', 'ESTRELLA', 'ESTRELLA'),
    ('ESMR', 'ESMERALDA', 'FILO DE AGUA', np.nan, np.nan, 'CALDAS', 'ESMECAMP', 'SAN EUGENIO'),
    ('SNFR', 'SAN FRANCISCO', 'FILO DE AGUA', np.nan, np.nan, 'CALDAS', 'SANFRANC', 'SAN FRANCISCO'),
    ('SMI1', 'SAN MIGUEL', 'FILO DE AGUA', np.nan, np.nan, 'ANTIOQUIA', 'SMIGCALD', 'SAN MIGUEL')],
    dtype=[('Values_Code', 'O'), ('Values_Name', 'O'), ('Values_Disp', 'O'),
           ('Values_Code_Embalse', 'O'), ('Values_Name_Embalse', 'O'),
           ('Values_HydroRegion', 'O'), ('Values_Code_Rio', 'O'), ('Values_Name_Rio', 'O')])

df = pd.DataFrame(hidro)

# Coordenadas aproximadas (lat, lon) de cada embalse.
COORD_EMBALSES = {
    'ALTOANCH': (3.545, -76.875),
    'ELQUIMBO': (2.200, -75.640),
    'BETANIA':  (2.660, -75.430),
    'CALIMA1':  (3.880, -76.530),
    'ESMERALD': (4.900, -73.330),
    'PENOL':    (6.240, -75.160),
    'TRONERAS': (6.800, -75.330),
    'MIRAFLOR': (6.730, -75.270),
    'GUAVIO':   (4.700, -73.430),
    'ITUANGO':  (7.080, -75.680),
    'SANLOREN': (6.390, -75.020),
    'RIOGRAN2': (6.530, -75.480),
    'MIEL1':    (5.560, -74.900),
    'AGREGADO': (4.530, -74.280),   # embalse del Muña (referencia del agregado Bogotá)
    'CHUZA':    (4.620, -73.740),
    'PLAYAS':   (6.300, -74.940),
    'PORCE2':   (6.760, -75.170),
    'PORCE3':   (6.910, -75.150),
    'PRADO':    (3.760, -74.880),
    'SALVAJIN': (2.900, -76.700),
    'PUNCHINA': (6.210, -74.850),
    'SOGAMOSO': (6.980, -73.280),
    'URRA1':    (7.960, -76.250),
}

# Coordenadas aproximadas del punto de captación / llegada de cada río.
# min_km2: área aferente mínima del tramo HydroRIVERS al que se ajusta el punto.
COORD_RIOS = {
    #  código      nombre del río (cartográfico)   lat     lon     min_km2
    'ALTOANCH': ('Anchicayá',                     3.545, -76.875,   300),
    'BAJOANCH': ('Digua',                         3.598, -76.850,   200),
    'QUIMMAGD': ('Magdalena (El Quimbo)',         2.180, -75.650,  5000),
    'BETAMAG1': ('Magdalena (Betania)',           2.680, -75.430, 10000),
    'CAL1CALM': ('Calima',                        3.880, -76.520,   100),
    'ESMEBATA': ('Batá',                          4.900, -73.330,   500),
    'DESVCHIV': ('Desv. Chivor (Rucio/Negro)',    4.960, -73.250,    20),
    'PENONARE': ('Nare',                          6.230, -75.170,   300),
    'DESVIEPM': ('Desv. EEPPM (Nechí-Pajarito-Dolores)', 6.850, -75.420, 50),
    'BOCATENC': ('Concepción',                    6.420, -75.250,    50),
    'TRONGUAD': ('Guadalupe',                     6.790, -75.330,   100),
    'MIRFTENC': ('Tenche',                        6.720, -75.280,    30),
    'GUAVGUAV': ('Guavio',                        4.710, -73.420,   500),
    'DESVBATA': ('Desv. Batatas',                 4.840, -73.230,    20),
    'ITUACAUC': ('Cauca (Ituango)',               7.080, -75.690, 20000),
    'SLORNARE': ('Nare (San Lorenzo)',            6.400, -75.030,   500),
    'RGR2RGRD': ('Grande',                        6.540, -75.480,   200),
    'PTEHMIEL': ('La Miel',                       5.560, -74.910,   300),
    'DESVGUAR': ('Desv. Guarinó',                 5.400, -74.950,   100),
    'DESVMANS': ('Desv. Manso',                   5.680, -74.960,    50),
    'ALICBOGO': ('Bogotá',                        4.560, -74.310,  3000),
    'EMBACHUZ': ('Chuza',                         4.630, -73.740,    20),
    'PP-2POR1': ('Porce (Porce II)',              6.760, -75.170,  2000),
    'PP-3PORC': ('Porce (Porce III)',             6.910, -75.150,  2500),
    'EMBAPRAD': ('Prado',                         3.760, -74.880,   300),
    'SALVCAUC': ('Cauca (Salvajina)',             2.900, -76.700,  2000),
    'PUNCGUAT': ('Guatapé / Samaná N.',           6.210, -74.850,   200),
    'SOGASOGA': ('Sogamoso',                      6.980, -73.280, 15000),
    'URR1SINU': ('Sinú',                          7.960, -76.250,  3000),
    'AMOYAMOY': ('Amoyá',                         3.870, -75.640,   200),
    'CLLRPORC': ('Porce (Carlos Lleras)',         6.480, -75.330,   800),
    'CUCUCUCU': ('Cucuana',                       3.940, -75.480,   200),
    'DESVSMAR': ('Desv. San Marcos',              3.990, -75.520,    20),
    'ESCMNEGR': ('Negro (Escuela de Minas)',      6.120, -75.370,   100),
    'CAMECAMP': ('Campoalegre',                   4.990, -75.700,    50),
    'CAMECHIN': ('Chinchiná',                     4.990, -75.600,   200),
    'ESTRELLA': ('La Estrella',                   5.040, -75.580,    20),
    'ESMECAMP': ('San Eugenio',                   4.960, -75.640,    20),
    'SANFRANC': ('San Francisco',                 5.030, -75.720,    20),
    'SMIGCALD': ('Calderas',                      6.130, -75.050,    50),
}

# ---------------------------------------------------------------------------
# 2. Descarga y carga de capas geográficas
# ---------------------------------------------------------------------------
DIR = Path(__file__).resolve().parent / 'datos_geo'
URLS = {
    'paises': 'https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip',
    'deptos': 'https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces.zip',
    'rios':   'https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_sa_shp.zip',
}
BBOX = (-80.0, -4.5, -66.0, 13.0)


def descargar(nombre):
    DIR.mkdir(exist_ok=True)
    destino = DIR / Path(URLS[nombre]).name
    if not destino.exists():
        print(f'Descargando {destino.name} ...')
        with requests.get(URLS[nombre], stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(destino, 'wb') as f:
                for bloque in r.iter_content(1 << 20):
                    f.write(bloque)
    return destino


paises = gpd.read_file(descargar('paises'))
colombia = paises[paises['ADM0_A3'] == 'COL']
vecinos = paises[paises['ADM0_A3'].isin(['VEN', 'ECU', 'PER', 'BRA', 'PAN'])]
deptos = gpd.read_file(descargar('deptos'))
deptos = deptos[deptos['adm0_a3'] == 'COL']

zip_rios = descargar('rios')
shp_rios = DIR / 'HydroRIVERS_v10_sa_shp' / 'HydroRIVERS_v10_sa.shp'
if not shp_rios.exists():
    with zipfile.ZipFile(zip_rios) as z:
        z.extractall(DIR)
rios = gpd.read_file(shp_rios, bbox=BBOX).set_index('HYRIV_ID')

# ---------------------------------------------------------------------------
# 3. Trazado de trayectorias aguas arriba
# ---------------------------------------------------------------------------
aguas_arriba = defaultdict(list)
for hid, nd in rios['NEXT_DOWN'].items():
    if nd != 0:
        aguas_arriba[nd].append(hid)
upland = rios['UPLAND_SKM'].to_dict()


# Área máxima para ríos pequeños vecinos de cauces mayores (evita ajustar al cauce principal)
MAX_KM2 = {'DESVBATA': 600, 'DESVCHIV': 600}


def ajustar(lat, lon, min_km2, max_km2=np.inf, radio=0.08):
    """Tramo más cercano al punto con min_km2 <= área aferente <= max_km2."""
    p = Point(lon, lat)
    warnings.filterwarnings('ignore', message='Geometry is in a geographic CRS')
    cand = rios.cx[lon - radio:lon + radio, lat - radio:lat + radio]
    cand = cand[cand['UPLAND_SKM'].between(min_km2, max_km2)]
    if cand.empty:
        raise ValueError(f'Sin tramo para ({lat}, {lon}) con >= {min_km2} km2')
    return cand.geometry.distance(p).idxmin()


def trazar_aguas_arriba(hid):
    """Recorre el cauce principal (mayor área aferente) hasta la cabecera."""
    tramo = [hid]
    while aguas_arriba.get(hid):
        hid = max(aguas_arriba[hid], key=upland.get)
        tramo.append(hid)
    return tramo


trayectorias = []
for cod, (nombre, lat, lon, min_km2) in COORD_RIOS.items():
    hid = ajustar(lat, lon, min_km2, MAX_KM2.get(cod, np.inf))
    ids = trazar_aguas_arriba(hid)
    geom = rios.loc[ids].geometry.union_all()
    dist_km = rios.geometry[hid].distance(Point(lon, lat)) * 111
    trayectorias.append({'Values_Code_Rio': cod, 'rio': nombre, 'ajuste_km': dist_km,
                         'km': rios.loc[ids, 'LENGTH_KM'].sum(),
                         'area_km2': upland[hid], 'geometry': geom})
tray = gpd.GeoDataFrame(trayectorias, crs=rios.crs)

# Red de fondo: ríos con área aferente > 3.000 km2 dentro de Colombia
fondo = rios[rios['UPLAND_SKM'] > 3000]
fondo = gpd.clip(fondo, colombia)

# ---------------------------------------------------------------------------
# 4. Mapa
# ---------------------------------------------------------------------------
COLORES_REGION = {'ANTIOQUIA': '#1f77b4', 'CENTRO': '#d62728', 'ORIENTE': '#2ca02c',
                  'VALLE': '#9467bd', 'CALDAS': '#ff7f0e', 'CARIBE': '#17becf'}
region_rio = df.drop_duplicates('Values_Code_Rio').set_index('Values_Code_Rio')['Values_HydroRegion']
tray['region'] = tray['Values_Code_Rio'].map(region_rio)
tray['desvio'] = tray['Values_Code_Rio'].str.startswith('DESV')

def rotulo(txt):
    """Nombre en tipo título conservando numerales romanos."""
    return ' '.join(p if p in ('II', 'III') else p.title() for p in txt.split())


# Desplazamiento de etiquetas (puntos) para evitar superposición en el panel de detalle
OFFSET = {'TRONERAS': (-55, 4), 'MIRAFLOR': (-62, -10), 'PORCE2': (6, -4),
          'PLAYAS': (8, 0), 'PENOL': (-34, 6), 'AGREGADO': (6, 6),
          '2QEK': (-48, -12), 'DVS1': (6, -12), 'HMIN': (-70, -10), 'SMI1': (6, -10),
          'ESMR': (6, -12), 'SNFR': (6, 2), 'CLL1': (6, -6)}

fig, axes = plt.subplots(1, 2, figsize=(20, 13), gridspec_kw={'width_ratios': [1, 1.15]})


def dibujar(ax, extent, etiquetas):
    vecinos.plot(ax=ax, color='#f2f2f2', edgecolor='#bbbbbb', lw=0.5)
    colombia.plot(ax=ax, color='#fbfaf5', edgecolor='#555555', lw=1.0)
    deptos.boundary.plot(ax=ax, color='#c9c9c9', lw=0.4)
    fondo.plot(ax=ax, color='#9ecae1', lw=fondo['UPLAND_SKM'].clip(upper=3e5) ** 0.25 / 8)
    for reg, sub in tray.groupby('region'):
        c = COLORES_REGION[reg]
        for es_desvio, estilo in ((False, '-'), (True, '--')):
            parte = sub[sub['desvio'] == es_desvio]
            if not parte.empty:
                parte.plot(ax=ax, color=c, lw=1.2 if es_desvio else 1.8, ls=estilo)

    # Conexión captación -> embalse para desvíos y ríos con captación distante
    for _, r in df.dropna(subset=['Values_Code_Embalse']).iterrows():
        la, lo = COORD_EMBALSES[r['Values_Code_Embalse']]
        _, lr, lor, _ = COORD_RIOS[r['Values_Code_Rio']]
        if abs(la - lr) + abs(lo - lor) > 0.02:
            ax.plot([lor, lo], [lr, la], color=COLORES_REGION[r['Values_HydroRegion']],
                    ls=':', lw=1.2)

    emb = df.dropna(subset=['Values_Code_Embalse']).drop_duplicates('Values_Code_Embalse')
    for _, r in emb.iterrows():
        la, lo = COORD_EMBALSES[r['Values_Code_Embalse']]
        ax.scatter(lo, la, s=110, marker='s', color=COLORES_REGION[r['Values_HydroRegion']],
                   edgecolor='k', lw=0.8, zorder=5)
        if etiquetas:
            ax.annotate(rotulo(r['Values_Name_Embalse']), (lo, la),
                        xytext=OFFSET.get(r['Values_Code_Embalse'], (5, 4)),
                        textcoords='offset points', fontsize=7.5, weight='bold', zorder=6)

    filo = df[df['Values_Disp'] == 'FILO DE AGUA'].drop_duplicates('Values_Code')
    for _, r in filo.iterrows():
        _, la, lo, _ = COORD_RIOS[r['Values_Code_Rio']]
        ax.scatter(lo, la, s=60, marker='^', color=COLORES_REGION[r['Values_HydroRegion']],
                   edgecolor='k', lw=0.6, zorder=5)
        if etiquetas:
            ax.annotate(rotulo(r['Values_Name']), (lo, la),
                        xytext=OFFSET.get(r['Values_Code'], (5, -9)),
                        textcoords='offset points', fontsize=6.5, style='italic', zorder=6)

    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.set_aspect('equal')
    ax.set_xlabel('Longitud')
    ax.set_ylabel('Latitud')
    ax.grid(ls=':', lw=0.4, color='#cccccc')


# Panel A: país completo; Panel B: zona andina (detalle)
dibujar(axes[0], (-79.2, -66.8, -4.3, 12.6), etiquetas=False)
DET = (-77.2, -72.8, 1.7, 8.3)
axes[0].add_patch(plt.Rectangle((DET[0], DET[2]), DET[1] - DET[0], DET[3] - DET[2],
                                fill=False, ec='k', lw=1, ls='--'))
axes[0].set_title('A. Colombia: embalses del SIN y ríos aportantes', loc='left', weight='bold')
dibujar(axes[1], DET, etiquetas=True)
axes[1].set_title('B. Detalle zona andina', loc='left', weight='bold')

leyenda = [Line2D([], [], color=c, lw=2, label=f'Región {r.title()}') for r, c in COLORES_REGION.items()]
leyenda += [
    Line2D([], [], marker='s', ls='', color='grey', mec='k', ms=9, label='Embalse'),
    Line2D([], [], marker='^', ls='', color='grey', mec='k', ms=8, label='Planta a filo de agua'),
    Line2D([], [], color='grey', lw=1.2, ls='--', label='Río desviado (trasvase)'),
    Line2D([], [], color='grey', lw=1.2, ls=':', label='Conexión captación–embalse'),
    Line2D([], [], color='#9ecae1', lw=2, label='Red hídrica principal (>3.000 km²)'),
]
axes[1].legend(handles=leyenda, loc='lower right', fontsize=8, framealpha=0.95)

fig.text(0.01, 0.01,
         'Fuente: elaboración propia con datos de XM (embalses y ríos SIN), HydroRIVERS v1.0 '
         '(Lehner y Grill, 2013) y Natural Earth. Trayectorias trazadas aguas arriba por el cauce '
         'principal desde el punto de captación. Coordenadas aproximadas.', fontsize=8, color='#555555')
plt.tight_layout(rect=(0, 0.02, 1, 1))

salida = Path(__file__).resolve().parent / 'mapa_embalses_colombia.png'
fig.savefig(salida, dpi=200)
print(f'Mapa guardado en {salida}')

# Tabla resumen de trayectorias
resumen = (tray[['Values_Code_Rio', 'rio', 'region', 'km', 'area_km2', 'ajuste_km']]
           .sort_values(['region', 'rio']).round(0))
print(resumen.to_string(index=False))
