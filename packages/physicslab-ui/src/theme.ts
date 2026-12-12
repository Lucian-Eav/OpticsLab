export const labThemes = {
  optics: { accent: '#8154D9', hover: '#946CE5', active: '#6B3FC4', soft: '#241C3B', border: '#5E3FA8' },
  electrodynamics: { accent: '#2879E8', hover: '#4A93F5', active: '#1B5EC0', soft: '#17253D', border: '#255BA8' },
  quantum: { accent: '#D94A9B', hover: '#EA6AB2', active: '#B4347E', soft: '#38182C', border: '#9E3470' },
  thermostat: { accent: '#E99A32', hover: '#F4B055', active: '#C77E1E', soft: '#382814', border: '#A86D20' },
  filter: { accent: '#35D6C0', hover: '#57E4D1', active: '#24B39F', soft: '#153230', border: '#258C7E' }
} as const;
export type LabTheme = keyof typeof labThemes;

export function applyLabTheme(element: HTMLElement, lab: LabTheme): void {
  element.dataset.lab = lab;
}
