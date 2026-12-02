"""Extended reading, grouped by experiment and ordered as it is taught."""

from .fringes import NOTES as FRINGES
from .imaging_guides import NOTES as IMAGING_GUIDES
from .matter import NOTES as MATTER

SECTIONS = MATTER | FRINGES | IMAGING_GUIDES
