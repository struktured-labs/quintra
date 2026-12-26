// The framed pages' own words (#1815, #1824). page_panel.c is in another bank
// and cannot read a page's strings, so a line is built in RAM first. Static:
// each page's bank gets its copy of the code, there is one of the source.
#ifndef QUINTRA_RENDER_PAGE_WORDS_H
#define QUINTRA_RENDER_PAGE_WORDS_H

#include "core/types.h"
#include "render/page_panel.h"

// `text` centred on columns x..19-x of row y, the rest of them cleared.
static void page_centred(u8 x, u8 y, const char *text) {
    u8 row[20];
    u8 i, n = 0;
    while (text[n]) ++n;
    for (i = 0; i < 20u; ++i) row[i] = 0;
    for (i = 0; i < n; ++i) row[(u8)((u8)((20u - n) >> 1) + i)] = PAGE_FONT((u8)text[i]);
    page_tiles(x, y, (u8)(20u - (u8)(x << 1)), row + x);
}

#endif
