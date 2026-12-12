"""Extended reading, grouped by experiment and ordered as it is taught."""

from .fringes import NOTES as FRINGES
from .imaging_guides import NOTES as IMAGING_GUIDES
from .matter import NOTES as MATTER
from .wave_matter_reading import NOTES as WAVE_MATTER
from .wave_solver_reading import NOTES as WAVE_SOLVERS
from .measure_reading import SECTIONS as INTERFACE_MEASUREMENTS
from .nearfield_reading import SECTIONS as NEAR_FIELD
from .film_reading import SECTIONS as FILMS
from .coherence_reading import SECTIONS as COHERENCE
from .surface_reading import SECTIONS as SURFACE
from .spectral_reading import SECTIONS as SPECTRAL
from .heterodyne_reading import SECTIONS as HETERODYNE
from .aperture_reading import SECTIONS as APERTURE
from .propagation_reading import SECTIONS as PROPAGATION
from .imaging_reading import SECTIONS as DIFFRACTION_IMAGING
from .holography_reading import SECTIONS as HOLOGRAPHY
from .vector_reading import SECTIONS as VECTOR
from .crystal_workshop_reading import SECTIONS as CRYSTALS
from .polar_measure_reading import SECTIONS as POLAR_MEASURE
from .active_polar_reading import SECTIONS as ACTIVE_POLAR
from .guide_reading import SECTIONS as GUIDED_OPTICS
from . import geometric_reading, gaussian_laser_reading
from . import dispersion_pack2_reading, light_matter_pack2_reading
from . import fourier_polar_pack3_reading, instruments_pack3_reading

SECTIONS = (MATTER | FRINGES | IMAGING_GUIDES | WAVE_MATTER | WAVE_SOLVERS
            | INTERFACE_MEASUREMENTS | NEAR_FIELD | FILMS | COHERENCE | SPECTRAL | SURFACE | HETERODYNE
            | APERTURE | PROPAGATION | DIFFRACTION_IMAGING | HOLOGRAPHY
            | VECTOR | CRYSTALS | POLAR_MEASURE | ACTIVE_POLAR | GUIDED_OPTICS)

for pack in (geometric_reading, gaussian_laser_reading, dispersion_pack2_reading, light_matter_pack2_reading,
             fourier_polar_pack3_reading, instruments_pack3_reading):
    for key, presets in pack.PRESETS.items():
        SECTIONS[key] = (("调节参数并比较", tuple(
            hint for (experiment, _), hint in pack.HINTS.items() if experiment == key
        )), ("预设对照", ("可对照的设置：" + "、".join(title for title, _ in presets) + "。",)))
