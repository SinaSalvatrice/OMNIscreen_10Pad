// Real JSON-name parser and real async cache, with read-only in-memory FatFs.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned UINT;
typedef uint32_t FSIZE_t;
typedef struct { unsigned pos; } FIL;
#define FA_READ 1
#define CC_SD_MACROS "/OMNIPAD"
#define CC_SD_MACRO_HEADER 40u
static bool cc_sd_worker_started=true,cc_sd_player_open,cc_sd_file_open,cc_sd_dir_open;
static uint32_t cc_sd_volume=12,now;
static unsigned lock_depth,io_calls;
static uint8_t file_data[24000];static unsigned file_size;
static bool file_missing;
static void chSysLock(void) { assert(!lock_depth);++lock_depth; }
static void chSysUnlock(void) { assert(lock_depth==1);--lock_depth; }
static uint32_t timer_read32(void) {return now;}
static void chThdSleepMilliseconds(unsigned ms) {assert(!lock_depth);now+=ms;}
static uint32_t cc_sd_get32(const uint8_t *p) {return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
static uint8_t cc_sd_mount(void) {assert(!lock_depth);++io_calls;return 0;}
static void cc_sd_macro_path(char *out,uint16_t action) {sprintf(out,"/OMNIPAD/%04X.OMP",action);}
static int f_open(FIL *f,const char *path,unsigned mode) {(void)path;(void)mode;assert(!lock_depth);++io_calls;f->pos=0;return file_missing;}
static FSIZE_t f_size(FIL *f) {(void)f;return file_size;}
static int f_read(FIL *f,void *out,UINT wanted,UINT *got) {
    assert(!lock_depth);++io_calls;
    *got=wanted<file_size-f->pos?wanted:file_size-f->pos;memcpy(out,file_data+f->pos,*got);f->pos+=*got;return 0;
}
static int f_lseek(FIL *f,FSIZE_t pos) {assert(!lock_depth);if(pos>file_size)return 1;f->pos=pos;return 0;}
static int f_close(FIL *f) {(void)f;assert(!lock_depth);return 0;}
#include "cc_sd_names.h"

static void source(const char *text) {
    memset(file_data,0,sizeof(file_data));memcpy(file_data,"OMS1",4);file_data[36]=3;
    memcpy(file_data+43,text,strlen(text));file_size=43+strlen(text);
}
static void name(const char *json,const char *expected) {
    source(json);char out[32]={0};bool found=cc_sd_name_read(0x8123,12,out);
    assert(found==(expected!=NULL));if(expected) assert(!strcmp(out,expected));
}
int main(void) {
    name("{\"name\":\"Google Fotos\"}","GOOGLE FOTOS");
    name("{\"launcher\":{\"name\":\"falsch\",\"x\":[{\"name\":\"auch falsch\"}]},\"name\":\"Mein Ordner\"}","MEIN ORDNER");
    name("{\"text\":\"\\\"name\\\":\\\"falsch\\\"\",\"name\":\"Richtig\"}","RICHTIG");
    name("{\"name\":\"Stra\\u00dfe \\u00c4\\u00f6\\u00fc\"}","STRASSE AEOEUE");
    name("{\"name\":\"Stra\xC3\x9F""e \xC3\x84\xC3\xB6\xC3\xBC\"}","STRASSE AEOEUE");
    name("{\"name\":\"Zitat \\\"A\\\" \\\\ Ordner\"}","ZITAT \"A\" \\ ORDNER");
    name("{\"name\":\"1234567890123456789012345678901234567890\"}","1234567890123456789012345678901");
    name("{\"workflow\":{\"blocks\":[{\"name\":\"falsch\"}]}}",NULL);
    name("{\"name\":\"kaputt\\uXY12\"}",NULL);
    name("{\"name\":\"ohne Ende}",NULL);
    name("{\"name\":\"\"}",NULL);
    source("{\"name\":\"Fotos\"}");
    char out[32]={0};unsigned io_before=io_calls;
    assert(!cc_sd_name_lookup(0x8123,12,out));assert(io_before==io_calls); // no I/O on input task
    cc_sd_player_open=true;cc_sd_names_worker_io();assert(io_before==io_calls);
    cc_sd_player_open=false;cc_sd_file_open=true;cc_sd_names_worker_io();assert(io_before==io_calls);
    cc_sd_file_open=false;cc_sd_dir_open=true;cc_sd_names_worker_io();assert(io_before==io_calls);
    cc_sd_dir_open=false;cc_sd_names_worker_io();assert(cc_sd_name_generation()==1);
    assert(cc_sd_name_lookup(0x8123,12,out) && !strcmp(out,"FOTOS"));
    assert(!cc_sd_name_lookup(0x8123,13,out));cc_sd_names_worker_io(); // wrong card identity
    assert(!cc_sd_name_lookup(0x8123,13,out));
    cc_sd_volume=13;now+=2001;assert(!cc_sd_name_lookup(0x8123,13,out));cc_sd_names_worker_io();
    assert(cc_sd_name_lookup(0x8123,13,out));
    // Missing card/file retries; a successful label must refresh the screen.
    file_missing=true;assert(!cc_sd_name_lookup(0x8124,13,out));cc_sd_names_worker_io();
    file_missing=false;now+=2001;assert(!cc_sd_name_lookup(0x8124,13,out));cc_sd_names_worker_io();
    assert(cc_sd_name_lookup(0x8124,13,out));
    memset(cc_sd_names,0,sizeof(cc_sd_names));
    for (unsigned i=0;i<64;++i) assert(!cc_sd_name_lookup(0x9000+i,13,out));
    assert(!cc_sd_name_lookup(0xA000,13,out)); // all queued: bounded capacity
    for (unsigned i=0;i<64;++i) cc_sd_names_worker_io();
    for (unsigned i=0;i<64;++i) assert(cc_sd_name_lookup(0x9000+i,13,out));
    assert(!cc_sd_name_lookup(0xA000,13,out));cc_sd_names_worker_io();assert(cc_sd_name_lookup(0xA000,13,out));
    // Header/truncated bytecode and a name beyond the read bound fail safely.
    source("{\"name\":\"No\"}");file_data[0]='X';assert(!cc_sd_name_read(0x8000,13,out));
    file_data[0]='O';file_data[36]=250;assert(!cc_sd_name_read(0x8000,13,out));
    source("{\"padding\":\"");memset(file_data+file_size,'x',17000);file_size+=17000;
    const char *suffix="\",\"name\":\"Too late\"}";memcpy(file_data+file_size,suffix,strlen(suffix));file_size+=strlen(suffix);
    assert(!cc_sd_name_read(0x8000,13,out));
    assert(!lock_depth);
    puts("SD names: JSON/UTF-8, nested metadata, secondary slots, async I/O, volume isolation, retries and bounded cache passed.");
}
