// Momentary targets are exclusive, including targets below the current layer.
// Each physical key owns a stack entry, even when targets are identical.
#pragma once

typedef struct {
    uint8_t owner;
    layer_state_t previous;
} omp_momentary_t;

static omp_momentary_t omp_momentary[OMP_KEYS + 1];
static uint8_t omp_momentary_count;

static void omp_momentary_event(uint8_t owner, uint8_t target, bool pressed) {
    if (target >= omp_profile.layer_count) return;
    if (pressed) {
        if (omp_momentary_count >= ARRAY_SIZE(omp_momentary)) return;
        omp_momentary[omp_momentary_count++] = (omp_momentary_t){owner, layer_state};
        layer_move(target);
        return;
    }
    for (uint8_t i = 0; i < omp_momentary_count; ++i) {
        if (omp_momentary[i].owner != owner) continue;
        const layer_state_t previous = omp_momentary[i].previous;
        if (i + 1u < omp_momentary_count) {
            // Releasing an outer key first must not resurrect it later.
            omp_momentary[i + 1u].previous = previous;
            for (uint8_t next = i + 1u; next < omp_momentary_count; ++next)
                omp_momentary[next - 1u] = omp_momentary[next];
            --omp_momentary_count;
        } else {
            --omp_momentary_count;
            layer_state_set(previous);
        }
        return;
    }
}

// A permanent selection commits the new layer. The physical MO keys still
// own their releases, but none may restore a layer from before the selection.
static void omp_momentary_commit(void) {
    omp_momentary_count = 0;
}

static void omp_momentary_release_all(void) {
    if (!omp_momentary_count) return;
    const layer_state_t previous = omp_momentary[0].previous;
    omp_momentary_count = 0;
    layer_state_set(previous);
}
