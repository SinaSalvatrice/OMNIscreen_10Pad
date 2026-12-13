#pragma once
#include <stdbool.h>
#include <stdint.h>
static bool omp_extended_macro_code(uint16_t code) {
    return (code>=0x5200u && code<0x5240u) || (code>=0x5260u && code<0x5280u) ||
           code==0x7820u || code==0x7823u || code==0x7824u || code==0x7827u ||
           code==0x7828u || code==0x7829u || (code>=0x7E40u && code<=0x7E50u);
}
static bool omp_extended_macro_hold(uint16_t code) {
    return (code>=0x5220u && code<0x5240u) || code==0x7E4Fu;
}
static bool omp_macro_step_valid(uint8_t op,uint16_t code) {
    if (op==4) return code>0 && code<=60000u;
    if (op>=1 && op<=3) return code>=4 && code<=0x1FFFu;
    if (op==5) return omp_extended_macro_code(code) && !(code>=0x5220u && code<0x5240u);
    return (op==6 || op==7) && omp_extended_macro_hold(code);
}
