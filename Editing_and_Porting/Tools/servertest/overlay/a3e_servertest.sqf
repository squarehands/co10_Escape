// SERVER TEST ONLY. Drives a zone through spawn, save and restore, and logs the result.
if(!isServer) exitWith {};
A3E_Test_Failures = 0;
private _check = {
	params ["_ok","_name",["_detail",""]];
	if(!_ok) then {A3E_Test_Failures = A3E_Test_Failures + 1;};
	diag_log text format ["[A3ETEST] %1 %2 %3",["FAIL","ok"] select _ok,_name,_detail];
};
private _alive = {
	params ["_zone"];
	private _n = 0;
	{_n = _n + ({alive _x} count units _x);} forEach (_zone get "groups");
	_n
};
diag_log text "[A3ETEST] START";

private _deadline = diag_tickTime + 300;
waitUntil {sleep 1; diag_tickTime > _deadline || {!isNil "A3E_Zones" && {!isNil "A3E_TestPlayer"}}};
[!isNil "A3E_TestPlayer","init passed the player gate"] call _check;
private _hasSite = {!isNil "A3E_Zones" && {(A3E_Zones findIf {!isNil "_x" && {(_x get "type") == "COMCENTER"}}) >= 0}};
waitUntil {sleep 1; diag_tickTime > _deadline || {call _hasSite}};
if !(call _hasSite) exitWith {
	diag_log text "[A3ETEST] FAIL communication centre zone created";
	diag_log text "[A3ETEST] RESULT FAIL";
};
sleep 30;

private _index = A3E_Zones findIf {!isNil "_x" && {(_x get "type") == "COMCENTER"} && {!(_x get "active")}};
[_index >= 0,"inactive communication centre available"] call _check;
if(_index < 0) exitWith {diag_log text "[A3ETEST] RESULT FAIL";};
private _zone = A3E_Zones select _index;

[_index] call A3E_fnc_activateZone;
private _groups = _zone get "groups";
[count _groups > 1,"zone spawned groups",count _groups] call _check;

// A manned gun: its only crew member is the case that used to be saved wrongly
private _pos = getMarkerPos (_zone get "marker");
private _gun = createVehicle [selectRandom a3e_arr_ComCenStaticWeapons, _pos, [], 20, "NONE"];
private _gunner = [_gun,A3E_VAR_Side_Opfor] call A3E_fnc_AddStaticGunner;
private _gunClass = typeOf _gun;
sleep 2;
[gunner _gun == _gunner,"gun manned before saving",_gunClass] call _check;

// One wiped out group must stay dead
{_x setDamage 1;} forEach (units (_groups select 0));
_groups pushBack (group _gunner);
sleep 2;
private _expected = [_zone] call _alive;

[_index] call A3E_fnc_deactivateZone;
sleep 2;
[isNull _gun,"gun removed with its zone"] call _check;
[_index] call A3E_fnc_activateZone;
sleep 2;

private _restored = [_zone] call _alive;
[_restored == _expected,"same number of survivors restored",[_expected,_restored]] call _check;
private _manned = false;
{
	{if(typeOf (vehicle _x) == _gunClass && {gunner (vehicle _x) == _x}) then {_manned = true;};} forEach units _x;
} forEach (_zone get "groups");
[_manned,"gun manned after restoring"] call _check;

// Leave everything running for a while so late script errors reach the log
sleep 60;
diag_log text format ["[A3ETEST] RESULT %1",["FAIL","PASS"] select (A3E_Test_Failures == 0)];
