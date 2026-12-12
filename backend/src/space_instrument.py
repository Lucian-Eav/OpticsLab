"""Mechanical dimensions in mm, shared by drawing and interception."""
CAMERA_RIM = 3.
CAMERA_DEPTH = 11.
OPTIC_RIM = .9
SQUARE_PLATES = {'object', 'slit', 'double_slit'}
RING_MOUNTS = {'lens', 'mirror', 'splitter', 'phase_plate', 'bandpass', 'nd_filter',
               'polarizer', 'waveplate', 'grating', 'rotator', 'film_stack', 'interface',
               'disk_stop', 'zone_plate', 'air_gap'}


def holder_radius(element, clear_radius):
    if element.kind == 'aperture':
        return max(12.5, 1.3 * clear_radius, element.params.get('outer_diameter_mm', 0.) / 2)
    if element.kind in SQUARE_PLATES:
        return max(10., clear_radius)
    if element.kind in RING_MOUNTS:
        return clear_radius + OPTIC_RIM
    return clear_radius
