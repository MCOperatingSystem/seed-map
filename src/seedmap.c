// SPDX-License-Identifier: GPL-3.0-or-later
// Small C front for cubiomes (vendor/cubiomes, MIT), loaded by the Seed Map
// with ctypes. Every function is safe to call from several threads at once: each
// thread keeps its own generator, set up again only when the world changes.

#include "../vendor/cubiomes/generator.h"
#include "../vendor/cubiomes/finders.h"
#include "../vendor/cubiomes/util.h"

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct
{
    Generator g;
    SurfaceNoise sn;
    int ready, mc, dim, large;
    uint64_t seed;
    int sn_ready;
} World;

static __thread World *tw;

static unsigned char colors[256][3];
static int colors_ready;

static World *world(int mc, int dim, int large, uint64_t seed)
{
    if (!tw)
        tw = calloc(1, sizeof(World));
    if (!tw->ready || tw->mc != mc || tw->large != large)
    {
        setupGenerator(&tw->g, mc, large ? LARGE_BIOMES : 0);
        tw->ready = 1;
        tw->mc = mc;
        tw->large = large;
        tw->dim = 99;
    }
    if (tw->dim != dim || tw->seed != seed)
    {
        applySeed(&tw->g, dim, seed);
        tw->dim = dim;
        tw->seed = seed;
        tw->sn_ready = 0;
    }
    return tw;
}

int sm_version(const char *name) { return str2mc(name); }
const char *sm_version_name(int mc) { return mc2str(mc); }
int sm_newest(void) { return MC_NEWEST; }
const char *sm_biome_name(int mc, int id) { return biome2str(mc, id); }

void sm_biome_color(int id, unsigned char *rgb)
{
    if (!colors_ready)
    {
        initBiomeColors(colors);
        colors_ready = 1;
    }
    if (id < 0 || id > 255)
        id = 0;
    memcpy(rgb, colors[id], 3);
}

// Biomes of an area as RGB (w*h*3 bytes). x, z and the size are in cells of
// `scale` blocks (1, 4, 16, 64 or 256); y is a block height (used from 1.18).
// Returns 0 when it worked.
int sm_biome_image(int mc, int dim, int large, uint64_t seed, int scale,
                   int x, int z, int w, int h, int y, unsigned char *rgb)
{
    World *wd = world(mc, dim, large, seed);
    Range r = {scale, x, z, w, h, scale == 1 ? y : y >> 2, 1};
    int *ids = allocCache(&wd->g, r);
    if (!ids)
        return -1;
    int err = genBiomes(&wd->g, ids, r);
    if (!err)
    {
        if (!colors_ready)
        {
            initBiomeColors(colors);
            colors_ready = 1;
        }
        for (int i = 0; i < w * h; i++)
        {
            int id = ids[i];
            if (id < 0 || id > 255)
                id = 0;
            memcpy(rgb + 3 * i, colors[id], 3);
        }
    }
    free(ids);
    return err;
}

int sm_biome_at(int mc, int dim, int large, uint64_t seed, int x, int y, int z)
{
    World *wd = world(mc, dim, large, seed);
    return getBiomeAt(&wd->g, 4, x >> 2, y >> 2, z >> 2);
}

// 1 byte per chunk: 1 where slimes spawn.
void sm_slime_chunks(uint64_t seed, int cx, int cz, int w, int h, unsigned char *out)
{
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++)
            out[j * w + i] = (unsigned char) isSlimeChunk(seed, cx + i, cz + j);
}

// Block size of one structure region, 0 when the structure is not in that version.
int sm_structure_region(int stype, int mc)
{
    StructureConfig sc;
    if (!getStructureConfig(stype, mc, &sc))
        return 0;
    return sc.regionSize * 16;
}

// Structures of one type whose position is in [x0,x1) x [z0,z1) (blocks) and that
// can really generate there. Writes x,z pairs to out and returns how many.
int sm_structures(int mc, int large, uint64_t seed, int stype,
                  int x0, int z0, int x1, int z1, int *out, int max)
{
    StructureConfig sc;
    if (!getStructureConfig(stype, mc, &sc))
        return 0;
    World *wd = world(mc, sc.dim, large, seed);
    int rs = sc.regionSize * 16;
    int rx0 = (int) floor((double) x0 / rs), rx1 = (int) floor((double) (x1 - 1) / rs);
    int rz0 = (int) floor((double) z0 / rs), rz1 = (int) floor((double) (z1 - 1) / rs);
    int n = 0;
    for (int rz = rz0; rz <= rz1 && n < max; rz++)
    {
        for (int rx = rx0; rx <= rx1 && n < max; rx++)
        {
            Pos p;
            if (!getStructurePos(stype, mc, seed, rx, rz, &p))
                continue;
            if (p.x < x0 || p.x >= x1 || p.z < z0 || p.z >= z1)
                continue;
            if (!isViableStructurePos(stype, &wd->g, p.x, p.z, 0))
                continue;
            if (stype == End_City && mc >= MC_1_9)
            {
                if (!wd->sn_ready)
                {
                    initSurfaceNoise(&wd->sn, DIM_END, seed);
                    wd->sn_ready = 1;
                }
                if (!isViableEndCityTerrain(&wd->g, &wd->sn, p.x, p.z))
                    continue;
            }
            if (mc >= MC_1_18 && sc.dim == DIM_OVERWORLD &&
                !isViableStructureTerrain(stype, &wd->g, p.x, p.z))
                continue;
            out[2 * n] = p.x;
            out[2 * n + 1] = p.z;
            n++;
        }
    }
    return n;
}

// Where players first spawn. Slow from 1.18 (searches the biomes).
void sm_spawn(int mc, int large, uint64_t seed, int *out)
{
    World *wd = world(mc, DIM_OVERWORLD, large, seed);
    Pos p = getSpawn(&wd->g);
    out[0] = p.x;
    out[1] = p.z;
}

// Strongholds, nearest ring first. Writes up to max x,z pairs; returns how many.
int sm_strongholds(int mc, int large, uint64_t seed, int *out, int max)
{
    if (mc < MC_B1_8)
        return 0;
    World *wd = world(mc, DIM_OVERWORLD, large, seed);
    StrongholdIter sh;
    initFirstStronghold(&sh, mc, seed);
    int n = 0;
    while (n < max)
    {
        int more = nextStronghold(&sh, &wd->g);
        out[2 * n] = sh.pos.x;
        out[2 * n + 1] = sh.pos.z;
        n++;
        if (more <= 0)
            break;
    }
    return n;
}

// Approximate ground height (blocks) and biome colour for an area in cells of 4
// blocks: Overworld and The End only. Returns 0 when it worked.
int sm_heights(int mc, int dim, int large, uint64_t seed, int x, int z, int w, int h,
               float *y, unsigned char *rgb)
{
    if (dim == DIM_NETHER)
        return -1;
    World *wd = world(mc, dim, large, seed);
    if (!wd->sn_ready)
    {
        initSurfaceNoise(&wd->sn, dim, seed);
        wd->sn_ready = 1;
    }
    int *ids = malloc(sizeof(int) * w * h);
    if (!ids)
        return -1;
    int err = mapApproxHeight(y, ids, &wd->g, &wd->sn, x, z, w, h);
    if (!err && rgb)
    {
        if (dim == DIM_END)
        {
            // mapApproxHeight leaves the ids alone in the End
            Range r = {4, x, z, w, h, 16, 1};
            int *e = allocCache(&wd->g, r);
            if (e && !genBiomes(&wd->g, e, r))
                memcpy(ids, e, sizeof(int) * w * h);
            free(e);
        }
        if (!colors_ready)
        {
            initBiomeColors(colors);
            colors_ready = 1;
        }
        for (int i = 0; i < w * h; i++)
        {
            int id = ids[i] < 0 || ids[i] > 255 ? 0 : ids[i];
            memcpy(rgb + 3 * i, colors[id], 3);
        }
    }
    free(ids);
    return err;
}


//==============================================================================
// Seed finder: looks for seeds with one spot that has everything asked for,
// e.g. "in a mushroom island, a jungle within 300 blocks, spawn within 500 and
// a stronghold right below". Distances are horizontal (x and z only).
//==============================================================================

enum { COND_BIOME = 1, COND_STRUCTURE = 2, COND_SPAWN = 3, COND_SLIME = 4 };
#define STRONGHOLD (-2)
#define MAXI 512

typedef struct
{
    int kind;   // COND_*
    int id;     // biome id (COND_BIOME) or structure id / STRONGHOLD (COND_STRUCTURE)
    int dist;   // within this many blocks of the spot (0: at the spot)
    int count;  // structures: at least this many
} Cond;

typedef struct
{
    Generator g;
    SurfaceNoise sn;
    int mc, large, ready, sn_ready, dim;
    uint64_t seed;
} Finder;

static __thread Finder *tf;

// Biomes already looked at for the seed being tried (many spots share them).
#define BCACHE (1 << 16)
static __thread uint64_t *bc_key;
static __thread int *bc_val;
static __thread uint32_t *bc_stamp;
static __thread uint32_t bc_now;

static int surface_biome(Generator *g, int x, int z)
{
    // From 1.18 biomes are 3D: take the one at sea level, where the ground usually is.
    int cx = x >> 2, cz = z >> 2;
    if (!bc_key)
    {
        bc_key = malloc(sizeof(uint64_t) * BCACHE);
        bc_val = malloc(sizeof(int) * BCACHE);
        bc_stamp = calloc(BCACHE, sizeof(uint32_t));
    }
    uint64_t key = ((uint64_t) (uint32_t) cx << 32) | (uint32_t) cz;
    uint32_t h = (uint32_t) ((key * 0x9e3779b97f4a7c15ULL) >> 48);
    if (bc_stamp[h] == bc_now && bc_key[h] == key)
        return bc_val[h];
    int id = getBiomeAt(g, 4, cx, 63 >> 2, cz);
    bc_key[h] = key;
    bc_val[h] = id;
    bc_stamp[h] = bc_now;
    return id;
}

static double dist2(int ax, int az, int bx, int bz)
{
    double dx = ax - bx, dz = az - bz;
    return dx * dx + dz * dz;
}

static int viable(Finder *f, int stype, int x, int z)
{
    int mc = f->mc;
    if (!isViableStructurePos(stype, &f->g, x, z, 0))
        return 0;
    if (stype == End_City && mc >= MC_1_9)
    {
        if (!f->sn_ready)
        {
            initSurfaceNoise(&f->sn, DIM_END, f->seed);
            f->sn_ready = 1;
        }
        if (!isViableEndCityTerrain(&f->g, &f->sn, x, z))
            return 0;
    }
    if (mc >= MC_1_18 && f->dim == DIM_OVERWORLD && !isViableStructureTerrain(stype, &f->g, x, z))
        return 0;
    return 1;
}

// Structures of one type within r of (cx, cz). With check == 0 only where they
// would be tried (no biomes needed, fast); strongholds always need the biomes.
static int list_structures(Finder *f, int stype, int cx, int cz, int r, int check,
                           Pos *out, int max)
{
    int n = 0, mc = f->mc;
    if (stype == STRONGHOLD)
    {
        if (f->dim != DIM_OVERWORLD || mc < MC_B1_8)
            return 0;
        StrongholdIter sh;
        initFirstStronghold(&sh, mc, f->seed);
        double reach = sqrt((double) cx * cx + (double) cz * cz) + r + 112;
        for (int i = 0; i < 128 && n < max; i++)
        {
            int more = nextStronghold(&sh, &f->g);
            if (dist2(sh.pos.x, sh.pos.z, cx, cz) <= (double) r * r)
                out[n++] = sh.pos;
            if (more <= 0 || dist2(sh.nextapprox.x, sh.nextapprox.z, 0, 0) > reach * reach)
                break;
        }
        return n;
    }
    StructureConfig sc;
    if (!getStructureConfig(stype, mc, &sc) || sc.dim != f->dim)
        return 0;
    int rs = sc.regionSize * 16;
    int rx0 = (int) floor((double) (cx - r) / rs), rx1 = (int) floor((double) (cx + r) / rs);
    int rz0 = (int) floor((double) (cz - r) / rs), rz1 = (int) floor((double) (cz + r) / rs);
    for (int rz = rz0; rz <= rz1 && n < max; rz++)
        for (int rx = rx0; rx <= rx1 && n < max; rx++)
        {
            Pos p;
            if (!getStructurePos(stype, mc, f->seed, rx, rz, &p))
                continue;
            if (dist2(p.x, p.z, cx, cz) > (double) r * r)
                continue;
            if (check && !viable(f, stype, p.x, p.z))
                continue;
            out[n++] = p;
        }
    return n;
}

static int biome_within(Generator *g, int biome, int cx, int cz, int r)
{
    if (r < 4)
        return surface_biome(g, cx, cz) == biome;
    // a grid fixed in the world, so that nearby spots share their samples
    int step = r <= 64 ? 8 : r <= 512 ? 16 : r <= 2048 ? 32 : 64;
    int gx = (int) floor((double) cx / step), gz = (int) floor((double) cz / step);
    int rings = r / step + 1;
    for (int k = 0; k <= rings; k++)
        for (int i = -k; i <= k; i++)
        {
            int pts[4][2] = {{i, -k}, {i, k}, {-k, i}, {k, i}};
            for (int s = 0; s < (k == 0 ? 1 : 4); s++)
            {
                if (s >= 2 && (i == -k || i == k))
                    continue;
                int x = (gx + pts[s][0]) * step, z = (gz + pts[s][1]) * step;
                if (dist2(x, z, cx, cz) > (double) r * r)
                    continue;
                if (surface_biome(g, x, z) == biome)
                    return 1;
            }
        }
    return 0;
}

static int slime_within(uint64_t seed, int x, int z, int r)
{
    int c0x = (x - r) >> 4, c1x = (x + r) >> 4, c0z = (z - r) >> 4, c1z = (z + r) >> 4;
    for (int cz = c0z; cz <= c1z; cz++)
        for (int cx = c0x; cx <= c1x; cx++)
        {
            // nearest point of the chunk to the spot
            int nx = x < cx * 16 ? cx * 16 : x > cx * 16 + 15 ? cx * 16 + 15 : x;
            int nz = z < cz * 16 ? cz * 16 : z > cz * 16 + 15 ? cz * 16 + 15 : z;
            if (dist2(nx, nz, x, z) <= (double) r * r && isSlimeChunk(seed, cx, cz))
                return 1;
        }
    return 0;
}

// Does the spot (x, z) have everything? Cheap checks first.
static int spot_ok(Finder *f, const Cond *conds, int n, int x, int z, Pos spawn)
{
    Pos buf[MAXI];
    for (int i = 0; i < n; i++)
    {
        const Cond *k = &conds[i];
        if (k->kind == COND_SPAWN && dist2(x, z, spawn.x, spawn.z) > (double) k->dist * k->dist)
            return 0;
        if (k->kind == COND_SLIME && !slime_within(f->seed, x, z, k->dist))
            return 0;
        if (k->kind == COND_STRUCTURE && k->id != STRONGHOLD &&
            list_structures(f, k->id, x, z, k->dist, 0, buf, k->count) < k->count)
            return 0;
    }
    for (int i = 0; i < n; i++)
        if (conds[i].kind == COND_BIOME && conds[i].dist < 4 &&
            surface_biome(&f->g, x, z) != conds[i].id)
            return 0;
    for (int i = 0; i < n; i++)
        if (conds[i].kind == COND_STRUCTURE &&
            list_structures(f, conds[i].id, x, z, conds[i].dist, 1, buf, conds[i].count) < conds[i].count)
            return 0;
    for (int i = 0; i < n; i++)
        if (conds[i].kind == COND_BIOME && conds[i].dist >= 4 &&
            !biome_within(&f->g, conds[i].id, x, z, conds[i].dist))
            return 0;
    return 1;
}

static uint64_t splitmix(uint64_t *s)
{
    uint64_t z = (*s += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

// How far apart spots are tried around a point when anything within r counts.
static int spot_step(int r)
{
    int s = r / 6;
    return s < 8 ? 8 : s > 64 ? 64 : s;
}

// Tries `tries` seeds (random from *state, or *state, *state+1, ... when random is 0)
// for a spot in dimension dim that is within `area` blocks of 0,0 (or of the spawn
// when there is a spawn condition) and meets every condition. Each match writes
// seed to seeds[] and spot x,z + spawn x,z to info[4*i..]. Returns the matches.
int sm_search(int mc, int large, int dim, const Cond *conds, int n, int area, int random,
              uint64_t *state, int tries, uint64_t *seeds, int *info, int max)
{
    if (!tf)
        tf = calloc(1, sizeof(Finder));
    Finder *f = tf;
    if (!f->ready || f->mc != mc || f->large != large)
    {
        setupGenerator(&f->g, mc, large ? LARGE_BIOMES : 0);
        f->mc = mc;
        f->large = large;
        f->ready = 1;
    }
    f->dim = dim;

    // The anchor: the structure that must be closest to the spot, else the spawn.
    const Cond *anchor = NULL, *spawncond = NULL;
    for (int i = 0; i < n; i++)
    {
        if (conds[i].kind == COND_STRUCTURE && (!anchor || conds[i].dist < anchor->dist))
            anchor = &conds[i];
        if (conds[i].kind == COND_SPAWN && (!spawncond || conds[i].dist < spawncond->dist))
            spawncond = &conds[i];
    }
    if (spawncond && dim != DIM_OVERWORLD)
        return 0;

    int found = 0;
    Pos inst[MAXI];
    for (int t = 0; t < tries && found < max; t++)
    {
        uint64_t seed = random ? splitmix(state) : (*state)++;
        f->seed = seed;
        f->sn_ready = 0;
        if (++bc_now == 0)
        {
            if (bc_stamp)
                memset(bc_stamp, 0, sizeof(uint32_t) * BCACHE);
            bc_now = 1;
        }

        // Where the spot can be: around 0,0, or around the spawn (which is never far
        // from 0,0, so before knowing it allow 3000 blocks more).
        int ax = 0, az = 0, ar = spawncond ? spawncond->dist + 3000 : area;
        if (anchor && anchor->id != STRONGHOLD &&
            list_structures(f, anchor->id, ax, az, ar + anchor->dist, 0, inst, 1) == 0)
            continue;

        applySeed(&f->g, dim, seed);
        Pos spawn = {0, 0};
        if (spawncond)
        {
            spawn = getSpawn(&f->g);
            ax = spawn.x;
            az = spawn.z;
            ar = spawncond->dist;
        }

        int hit = 0, hx = 0, hz = 0;
        if (anchor)
        {
            int ni = list_structures(f, anchor->id, ax, az, ar + anchor->dist, 1, inst, MAXI);
            for (int j = 0; j < ni && !hit; j++)
            {
                int r = anchor->dist, s = spot_step(r);
                for (int dz = -r; dz <= r && !hit; dz += r ? s : 1)
                    for (int dx = -r; dx <= r && !hit; dx += r ? s : 1)
                    {
                        int x = inst[j].x + dx, z = inst[j].z + dz;
                        if (dist2(x, z, inst[j].x, inst[j].z) > (double) r * r)
                            continue;
                        if (dist2(x, z, ax, az) > (double) ar * ar)
                            continue;
                        if (spot_ok(f, conds, n, x, z, spawn))
                        {
                            hit = 1;
                            hx = x;
                            hz = z;
                        }
                    }
            }
        }
        else
        {
            // no structure: try spots from the middle of the area outwards
            int s = spot_step(ar);
            if (s > 32)
                s = 32;
            int rings = ar / s;
            for (int k = 0; k <= rings && !hit; k++)
                for (int i = -k; i <= k && !hit; i++)
                {
                    int pts[4][2] = {{i, -k}, {i, k}, {-k, i}, {k, i}};
                    for (int q = 0; q < (k == 0 ? 1 : 4) && !hit; q++)
                    {
                        if (q >= 2 && (i == -k || i == k))
                            continue;
                        int x = ax + pts[q][0] * s, z = az + pts[q][1] * s;
                        if (dist2(x, z, ax, az) > (double) ar * ar)
                            continue;
                        if (spot_ok(f, conds, n, x, z, spawn))
                        {
                            hit = 1;
                            hx = x;
                            hz = z;
                        }
                    }
                }
        }
        if (!hit)
            continue;
        if (!spawncond)
        {
            if (dim != DIM_OVERWORLD)
                applySeed(&f->g, DIM_OVERWORLD, seed);
            spawn = getSpawn(&f->g);
            f->dim = dim;
        }
        seeds[found] = seed;
        info[4 * found] = hx;
        info[4 * found + 1] = hz;
        info[4 * found + 2] = spawn.x;
        info[4 * found + 3] = spawn.z;
        found++;
    }
    return found;
}

// Biome ids of a dimension in a version, for the finder's lists. Returns how many.
int sm_biome_ids(int mc, int dim, int *out, int max)
{
    int n = 0;
    for (int id = 0; id < 256 && n < max; id++)
    {
        if (!biome2str(mc, id) || getDimension(id) != dim)
            continue;
        if (dim == DIM_OVERWORLD && !isOverworld(mc, id))
            continue;
        if (dim == DIM_NETHER && mc < MC_1_16_1 && id != nether_wastes)
            continue;
        out[n++] = id;
    }
    return n;
}

//==============================================================================
// 3D view, drawn on the CPU (no graphics driver involved): a height field seen
// from a camera, one screen column at a time, nearest ground first.
//==============================================================================

#define NO_GROUND (-10000.0f)

// Turns raw heights and biome colours (from sm_heights) into what is drawn: water
// at sea level over low ground, light from the slope, and no ground in the End's void.
void sm_prepare_scene(float *h, unsigned char *rgb, int n, int is_end)
{
    float *src = malloc(sizeof(float) * n * n);
    if (!src)
        return;
    memcpy(src, h, sizeof(float) * n * n);
    for (int j = 0; j < n; j++)
        for (int i = 0; i < n; i++)
        {
            int k = j * n + i;
            unsigned char *c = rgb + 3 * k;
            if (is_end && src[k] <= 0)
            {
                h[k] = NO_GROUND;
                continue;
            }
            float l = src[i > 0 ? k - 1 : k], r = src[i < n - 1 ? k + 1 : k];
            float u = src[j > 0 ? k - n : k], d = src[j < n - 1 ? k + n : k];
            float dx = (r - l) / 8.0f, dz = (d - u) / 8.0f;
            // light from the north-west, from above
            float nx = -dx, ny = 1.0f, nz = -dz;
            float len = sqrtf(nx * nx + ny * ny + nz * nz);
            float shade = (-0.5f * nx + 0.8f * ny - 0.35f * nz) / (len * 1.0124f);
            if (shade < 0.25f)
                shade = 0.25f;
            shade = shade * 0.85f + 0.15f;
            for (int q = 0; q < 3; q++)
            {
                float v = c[q] * shade;
                c[q] = (unsigned char) (v > 255 ? 255 : v);
            }
            if (!is_end && src[k] < 63)
            {
                float depth = 63 - src[k];
                float a = 0.55f + (depth > 30 ? 30 : depth) * 0.012f;
                const float w[3] = {38, 90, 215};
                for (int q = 0; q < 3; q++)
                    c[q] = (unsigned char) (c[q] * (1 - a) + w[q] * a);
                h[k] = 63;
            }
        }
    free(src);
}

// Draws the scene into out (w*hgt*3 RGB). The ground is n*n cells of `cell` blocks
// starting at block (x0, z0). The camera is at (cx, cy, cz) looking along yaw
// (radians, 0 = north), with the horizon at screen row `horizon`.
void sm_render(const float *h, const unsigned char *rgb, int n, float x0, float z0, float cell,
               float cx, float cy, float cz, float yaw, float horizon, float focal,
               float maxdist, int w, int hgt, unsigned char *out)
{
    // sky: lighter towards the horizon
    for (int y = 0; y < hgt; y++)
    {
        float t = horizon > 0 ? (float) y / horizon : 1;
        if (t > 1)
            t = 1;
        unsigned char s[3] = {(unsigned char) (110 + 80 * t), (unsigned char) (160 + 60 * t), 245};
        for (int x = 0; x < w; x++)
            memcpy(out + 3 * (y * w + x), s, 3);
    }
    const float fog[3] = {190, 220, 245};
    float fx = sinf(yaw), fz = -cosf(yaw); // forward, in blocks
    float rx = cosf(yaw), rz = sinf(yaw);  // right
    for (int x = 0; x < w; x++)
    {
        float off = (x - w * 0.5f) / focal;
        float dx = fx + rx * off, dz = fz + rz * off; // ray, its forward part is 1
        int ybuf = hgt;
        float z = 1.0f;
        while (z < maxdist && ybuf > 0)
        {
            float px = cx + dx * z, pz = cz + dz * z;
            int i = (int) floorf((px - x0) / cell), j = (int) floorf((pz - z0) / cell);
            float step = 1.0f + z * 0.008f;
            if (i >= 0 && j >= 0 && i < n && j < n)
            {
                int k = j * n + i;
                float gh = h[k];
                if (gh > NO_GROUND)
                {
                    int sy = (int) ((cy - gh) / z * focal + horizon);
                    if (sy < ybuf)
                    {
                        int top = sy < 0 ? 0 : sy;
                        float f = z / maxdist;
                        f = f * f * 0.85f;
                        unsigned char c[3];
                        for (int q = 0; q < 3; q++)
                            c[q] = (unsigned char) (rgb[3 * k + q] * (1 - f) + fog[q] * f);
                        for (int y = top; y < ybuf; y++)
                            memcpy(out + 3 * (y * w + x), c, 3);
                        ybuf = top;
                    }
                }
            }
            z += step;
        }
    }
}
