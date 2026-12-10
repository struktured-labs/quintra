/* Host-side shim for scripts/check_decl_after_stmt.py, never seen by SDCC.
   GBDK's BANKREF() expands to an inline __asm block clang cannot parse;
   replace it with an equivalent-for-parsing declaration. */
#include_next <gb/gb.h>
#undef BANKREF
#define BANKREF(VARNAME) extern int __bankref_ ## VARNAME;
#undef BANK
#define BANK(VARNAME) ((unsigned char)1)
