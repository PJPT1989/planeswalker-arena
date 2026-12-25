// The rules' numbers, dumped from the Godot game (tools/dump_arenas.gd writes data.json).
import D from './data.json';

export default D;
export const { WALKERS, WALKER_ORDER, WEAPONS, WEAPON_ORDER, ITEMS, MODES, MODE_ORDER, SKILLS, MAPS } = D;
export const mapById = id => MAPS.find(m => m.id === id) || MAPS[0];
export const mapsFor = mode => MAPS.filter(m => m.modes.includes(mode));
export const teamColor = t => (t === 0 || t === 1 ? D.TEAM_COLORS[t] : D.FFA_COLOR);
export const isWeapon = kind => kind.startsWith('w:');
