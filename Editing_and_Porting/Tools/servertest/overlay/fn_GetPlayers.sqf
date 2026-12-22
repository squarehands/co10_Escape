// SERVER TEST ONLY. Stands in for a connected player so that initServer runs
// past its "wait for players" gate. Never part of a released mission.
if(isNil "A3E_TestPlayer") then {
	if(isNil "A3E_VAR_Side_Blufor" || isNil "A3E_StartPos") exitWith {};
	private _grp = createGroup A3E_VAR_Side_Blufor;
	A3E_TestPlayer = _grp createUnit ["B_Soldier_F", A3E_StartPos, [], 0, "NONE"];
	A3E_TestPlayer allowDamage false;
	A3E_TestPlayer setCaptive true;
	A3E_TestPlayer disableAI "ALL";
};
if(isNil "A3E_TestPlayer") then {[]} else {[A3E_TestPlayer]};
