// Uses the real tile renderer and real generated key geometry.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define OMP_KEYS 12
#define OMP_LAYERS 12
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define MIN(a,b) ((a)<(b)?(a):(b))
#define C_WHITE 0xFFFFu
#include "fixture_layers.h"
#include "fixture_types.h"
static struct { uint8_t layer_count; omp_layer_t layers[OMP_LAYERS]; uint32_t sd_volume; } omp_profile;
static bool omp_enabled=true;
static uint8_t cc_last_key=255;
static uint16_t pixels[240][320];
static const cc_key_shape_t *bounds;
static unsigned draws;
static void lcd_fill(uint16_t x,uint16_t y,uint16_t w,uint16_t h,uint16_t color) {
    assert(w && h && x+w<=320 && y+h<=240);
    if (bounds) assert(x>=bounds->x && y>=bounds->y && x+w<=bounds->x+bounds->w && y+h<=bounds->y+bounds->h);
    for (unsigned r=y;r<y+h;++r) for (unsigned c=x;c<x+w;++c) pixels[r][c]=color;
    ++draws;
}
static bool fake_name_ready;
static bool cc_sd_name_lookup(uint16_t code,uint32_t volume,char out[32]) {
    (void)volume;
    if (fake_name_ready && code==0x8000) { strcpy(out,"MEIN ORDNER"); return true; }
    return false;
}
static void cc_map_native_key(uint8_t i,uint8_t selected,const cc_layer_desc_t *desc,omp_key_t *key);
#include "cc_layer_map.h"
#include "fixture_native.h"

static void expect(uint16_t code,const omp_key_t *key,const char *label) {
    char out[32];cc_map_action(code,key,out);assert(strcmp(out,label)==0);
}
int main(int argc,char **argv) {
    omp_profile.layer_count=12;
    for (unsigned l=0;l<12;++l) snprintf(omp_profile.layers[l].name,16,"LAYER %u",l);
    strcpy(omp_profile.layers[3].name,"TEXT");
    omp_key_t key={.mode=1,.codes={0x0106,0x5223,0x7700,0x8000,0x7E50}};
    expect(0x0106,&key,"COPY");expect(0x5223,&key,"~TEXT");expect(0x5203,&key,">TEXT");
    expect(0x7E50,&key,"LAST LYR");expect(0x0A16,&key,"SNIP");expect(0x0950,&key,"DESK <");
    expect(0x0307,&key,"C+S+D");expect(0x1504,&key,"RC+A+A");
    expect(0x1D,&key,"Y");expect(0x1C,&key,"Z");expect(0x7700,&key,"MACRO1");
    expect(0x8000,&key,"MAKRO");
    fake_name_ready=true;expect(0x8000,&key,"MEIN ORDNER");fake_name_ready=false;expect(0xE6,&key,"ALTGR");expect(0x62,&key,"KP 0");
    omp_profile.layers[0].keys[0]=(omp_key_t){.mode=1,.codes={0,0x7700},.label="MY MACRO"};
    expect(0x7700,&key,"MY MACRO");
    // Enumerate the wire's whole keycode range, including malformed/reserved
    // values: bounded strings, no action execution, no writes into the profile.
    for (unsigned code=0;code<=0xFFFF;++code) {
        struct { unsigned before; char out[32]; unsigned after; } guard={.before=0x1234,.after=0x5678};
        memset(guard.out,0x7F,32);cc_map_action(code,&key,guard.out);
        assert(memchr(guard.out,0,32));assert(guard.before==0x1234 && guard.after==0x5678);
    }
    // Every shape, all modes, every subset of five gestures, long names and
    // holds without a single-tap action. No text pixel may escape its tile.
    for (unsigned k=0;k<10;++k) for (unsigned mode=0;mode<4;++mode)
        for (unsigned mask=0;mask<32;++mask) {
            omp_key_t *binding=&omp_profile.layers[0].keys[k];
            memset(binding,0,sizeof(*binding));binding->mode=mode;
            strcpy(binding->label,"LONG ACTION");
            for (unsigned slot=0;slot<5;++slot) if (mask&(1u<<slot)) binding->codes[slot]=0x5223+slot;
            bounds=&cc_key_shapes[k];
            cc_layer_key_tile(k,0,&cc_layers[0],0x07FF);
        }
    // All five gesture tags must appear, including the bottom H row. Empty
    // gestures remain absent; cycle mode ignores the inactive hold slot.
    omp_key_t *binding=&omp_profile.layers[0].keys[0];
    *binding=key;bounds=&cc_key_shapes[0];
    cc_layer_key_tile(0,0,&cc_layers[0],0x07FF);
    for (unsigned slot=0;slot<5;++slot) {
        unsigned count=0,y=bounds->y+5+slot*7;
        for (unsigned yy=y;yy<y+5;++yy) for (unsigned x=bounds->x+3;x<bounds->x+6u;++x) count+=pixels[yy][x]==0x07FF;
        assert(count>0);
    }
    // Standalone exceptions: K5 double-tap GAME/default, NAV PGDN hold,
    // unmodified NUMBERS/GAME keys, MEDIA K9, RGB local controls.
    omp_enabled=false;
    omp_key_t native={0};cc_map_native_key(4,9,&cc_layers[9],&native);
    assert(native.codes[1]==0x5201 && native.codes[4]==KC_LSFT);
    memset(&native,0,sizeof(native));cc_map_native_key(1,2,&cc_layers[2],&native);
    assert(native.codes[4]==KC_PGDN && native.codes[1]==0x5202);
    memset(&native,0,sizeof(native));cc_map_native_key(8,7,&cc_layers[7],&native);
    assert(native.mode==1 && native.codes[0]==cc_layers[7].taps[8] && native.codes[1]==0x5200);
    memset(&native,0,sizeof(native));cc_map_native_key(4,5,&cc_layers[5],&native);
    assert(native.codes[0]==0xFFFF);expect(native.codes[0],&native,"REC");
    memset(&native,0,sizeof(native));cc_map_native_key(8,5,&cc_layers[5],&native);
    expect(native.codes[0],&native,"PLAY");assert(native.codes[1]==0x5200);
    memset(&native,0,sizeof(native));cc_map_native_key(9,6,&cc_layers[6],&native);
    expect(native.codes[0],&native,"BACK");assert(native.mode==0);
    for (unsigned l=0;l<10;++l) for (unsigned k=0;k<10;++k) {
        bounds=&cc_key_shapes[k];cc_layer_key_tile(k,l,&cc_layers[l],0x07FF);
    }
    if (argc>1) {
        omp_enabled=true;bounds=NULL;memset(pixels,0,sizeof(pixels));
        for (unsigned k=0;k<10;++k) {
            omp_profile.layers[0].keys[k]=key;
            bounds=&cc_key_shapes[k];cc_layer_key_tile(k,0,&cc_layers[0],0x07FF);
        }
        FILE *file=fopen(argv[1],"wb");assert(file);fprintf(file,"P6\n320 240\n255\n");
        for (unsigned y=0;y<240;++y) for (unsigned x=0;x<320;++x) {
            uint16_t c=pixels[y][x];uint8_t rgb[]={((c>>11)&31)*255/31,((c>>5)&63)*255/63,(c&31)*255/31};
            fwrite(rgb,1,3,file);
        }
        fclose(file);
    }
    printf("Layer Map: 65,536 label codes, 1,280 profile tiles, 100 native tiles and five gesture rows passed (%u draw calls).\n",draws);
}
