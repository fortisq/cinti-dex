extends Node

## Game code for this project.
##
## Written by the DEX coder step, or by hand. DEX creates this file once and
## never regenerates it; main.gd and main.tscn are generated.

var main: Node3D = null


func setup(host: Node3D) -> void:
	main = host
