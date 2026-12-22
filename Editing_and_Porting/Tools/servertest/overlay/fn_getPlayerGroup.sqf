// SERVER TEST ONLY. See fn_GetPlayers.sqf in this folder.
private _players = call A3E_fnc_GetPlayers;
if(count _players > 0) then {group (_players select 0)} else {grpNull};
