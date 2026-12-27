idf_component_register(SRCS "spade_ctrl.c" "spade_safety.c" "spade_detect.c" "spade_link.c" "spade_nn.c" "spade_dnet.c" "spade_params.c" "spade_dnet_table.c"
                       INCLUDE_DIRS ".")
target_compile_options(${COMPONENT_LIB} PRIVATE -O2 -ffp-contract=off -Wall -Wextra)
