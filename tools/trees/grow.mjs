// Grows tree skeletons with EZ-Tree (MIT, Daniel Greenheck). No browser, no picture, no mesh:
// where every branch bends and where every leaf sits. trees.py makes the model out of it.
//
//   node grow.mjs EZ_TREE_FOLDER wishes.json skeletons.json
//
// wishes.json: [{ "id": "oak-01", "base": "oak_medium", "seed": 7, "options": { "branch": {...} } }]
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, wishesFile, outFile] = process.argv.slice(2);
const load = (...parts) => import(pathToFileURL(path.resolve(folder, ...parts)).href);
const THREE = await load('node_modules', 'three', 'three.module.js');
const { Tree } = await load('build', 'ez-tree.es.js');
const preset = (name) => JSON.parse(readFileSync(path.join(folder, 'src-lib', 'presets', `${name}.json`), 'utf8'));

const short = (value) => Math.round(value * 1e5) / 1e5;
const place = (v) => [short(v.x), short(v.y), short(v.z)];
const turn = (euler) => {
  const q = new THREE.Quaternion().setFromEuler(euler);
  return [short(q.x), short(q.y), short(q.z), short(q.w)];
};

// EZ-Tree lists its branches in the order they grew, without saying what grew out of what.
// Growing is a queue, so the same queue without the geometry gives every branch its parent.
function families(options, count) {
  const found = [];
  const queue = [{ parent: -1, level: 0 }];
  while (queue.length) {
    const branch = queue.shift();
    const number = found.push(branch) - 1;
    if (branch.level >= options.branch.levels) continue;
    const children = options.branch.children[branch.level] + (options.type === 'deciduous' ? 1 : 0);
    for (let child = 0; child < children; child++) queue.push({ parent: number, level: branch.level + 1 });
  }
  if (found.length !== count) throw new Error(`expected ${found.length} branches, EZ-Tree grew ${count}`);
  return found;
}

const trees = {};
for (const wish of JSON.parse(readFileSync(wishesFile, 'utf8'))) {
  const tree = new Tree();
  tree.options.copy(preset(wish.base));
  tree.options.copy(wish.options ?? {});
  tree.options.seed = wish.seed;
  tree.createGeometry({ sectionStride: 99, segmentFactor: 0.1, leafStride: 99 });
  const { branches, leaves } = tree.skeleton;
  const family = families(tree.options, branches.length);
  trees[wish.id] = {
    type: tree.options.type,
    branches: branches.map((branch, number) => ({
      ...family[number],
      at: branch.sections.map((section) => place(section.origin)),
      radius: branch.sections.map((section) => short(section.radius)),
    })),
    leaves: leaves.map((leaf) => ({ at: place(leaf.origin), turn: turn(leaf.orientation), size: short(leaf.size) })),
  };
}
writeFileSync(outFile, JSON.stringify(trees));
