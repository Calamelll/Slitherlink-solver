/* Print COUNT Loopy game IDs: loopygen PARAMS COUNT SEED   e.g. loopygen 7x7t0dh 10 myseed */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "puzzles.h"

extern const game thegame;

int main(int argc, char **argv)
{
    if (argc < 4) {
        fprintf(stderr, "usage: loopygen PARAMS COUNT SEED\n");
        return 1;
    }
    game_params *p = thegame.default_params();
    thegame.decode_params(p, argv[1]);
    const char *err = thegame.validate_params(p, true);
    if (err) {
        fprintf(stderr, "bad params: %s\n", err);
        return 1;
    }
    char *ps = thegame.encode_params(p, true);
    int n = atoi(argv[2]);
    random_state *rs = random_new(argv[3], strlen(argv[3]));
    for (int i = 0; i < n; i++) {
        char *aux = NULL;
        char *desc = thegame.new_desc(p, rs, &aux, false);
        printf("%s:%s\n", ps, desc);
        fflush(stdout);
        sfree(desc);
        sfree(aux);
    }
    return 0;
}

/* preset menus are only used by GUI front ends */
struct preset_menu *preset_menu_new(void) { return NULL; }
struct preset_menu *preset_menu_add_submenu(struct preset_menu *parent, char *title)
{ sfree(title); return NULL; }
void preset_menu_add_preset(struct preset_menu *menu, char *title, game_params *params)
{ sfree(title); }
