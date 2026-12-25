// The light and mood of each arena. `sun` must match the power arenas.py baked its bounce light with.
export const LOOK = {
  all: { sun: 3, sunCol: '#ffffff', fog: .004, fogCol: '#8090a0', fogPower: 1, exposure: 1, bloom: .17, sat: 1.06, eye: [0, 8, 0] },
  foundry: { sun: 3.6, sunCol: '#ffe2b8', fog: .003, fogCol: '#d8b890', fogPower: .8, exposure: 1.3 },
  plaza: { lift: '#2a2438', sun: 2.6, sunCol: '#ffb08a', fog: .004, fogCol: '#54486e', fogPower: .5, exposure: 1.5, eye: [0, 5, 10] },
  cathedral: { sun: 1.3, sunCol: '#9fb6ff', fog: .010, fogCol: '#1c2236', fogPower: .7, exposure: 1.9, sky: .55, lift: '#464c68', eye: [0, 5, 0] },
  skyruins: { sun: 4, sunCol: '#fff2dc', fog: .003, fogCol: '#a8c4e4', exposure: .95, bloom: .1 },
  furnace: { sun: 2, sunCol: '#e6d8a4', fog: .007, fogCol: '#4a4228', fogPower: .7, exposure: 1.6, pool: '#ff5a24', lift: '#2c1a14' },
  nyx: { lift: '#201c34', sun: 2, sunCol: '#c4c4ff', fog: .003, fogCol: '#2c1c58', fogPower: .6, exposure: 1.35, shadow: 72, eye: [0, 7, 20] },
  keeps: { sun: 4, sunCol: '#fff2dc', fog: .003, fogCol: '#b4cce4', exposure: .95, shadow: 80, pool: '#2c5a78', eye: [0, 8, 10] },
  temples: { sun: 3.8, sunCol: '#ffd49a', fog: .0045, fogCol: '#c8a878', fogPower: .8, exposure: 1.25, shadow: 76, pool: '#1e6a6a', eye: [0, 8, 10] },
  neon: { lift: '#54467a', sun: 1.3, sunCol: '#b0bcff', fog: .006, fogCol: '#2c1440', fogPower: .8, exposure: 1.55, bloom: .13, sky: .6, shadow: 72, eye: [0, 7, 14] },
  necropolis: { sun: 4.4, sunCol: '#ffe2ac', fog: .0035, fogCol: '#e8c890', exposure: .95, shadow: 72, eye: [0, 8, 14] },
};
