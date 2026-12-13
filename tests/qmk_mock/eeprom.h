#pragma once
#include <stddef.h>
#include <stdint.h>
void eeprom_read_block(void *,const void *,size_t);
void eeprom_update_block(const void *,void *,size_t);
void eeprom_update_dword(uint32_t *,uint32_t);
