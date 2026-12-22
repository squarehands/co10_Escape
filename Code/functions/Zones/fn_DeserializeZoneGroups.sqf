params["_zoneIndex"];

private _zone = A3E_Zones select _zoneIndex;
private _marker = _zone get "marker";
private _groups = [];
private _serializedGroups = _zone get "serializedgroups";

["Starting deserialization of zone "+str _zoneIndex,["Zones","Spawning","Serialization"]] call a3e_fnc_log;

{
		private _ser = _x;
		private _groupVehicles = [];
		private _homemarker = _ser get "_homemarker";
		private _units = _ser get "_units";
		private _vehicles = _ser get "_vehicles";
		private _side = _ser get "_side";
		private _taskstate = _ser get "_taskstate";
		{
			(values _x) params (keys _x);
			private _veh = createVehicle [_class, _pos, [], 0, "None"];
			_veh setposATL _pos;
			_veh setdir _dir;
			_veh setfuel _fuel;
			if(typeName(_dmg)=="ARRAY") then {
				{
					_veh setHitIndex [_foreachIndex,_x];
				} foreach _dmg#2;
			} else {
				_veh setdammage _dmg;
			};
			_groupVehicles pushBack _veh;
		} foreach _vehicles;
		private _grp = creategroup _side;
		{
			(values _x) params (keys _x);
			private _unit = _grp createUnit [_class, _pos, [], 0, "FORM"];
			_unit setposATL _pos;
			_unit setdir _dir;
			_unit setrank _rank;
			//Restores skill and event handlers. Has to run before the loadout is set, as it randomizes equipment
			if(_side == civilian) then {
				[_unit] call A3E_fnc_onCivilianSpawn;
			} else {
				[_unit] call A3E_fnc_onEnemySoldierSpawn;
			};
			_unit setUnitLoadout[_loadout,false];
			if(typeName(_dmg)=="ARRAY") then {
				{
					_unit setHitIndex [_foreachIndex,_x];
				} foreach _dmg#2;
			} else {
				_unit setdammage _dmg;
			};
			if("_vehicleIndex" in _x) then {
				private _veh = _groupVehicles select _vehicleIndex;
				_vehiclePosition params ["_role","_cargoIndex","_turretPath"];
				switch(_role) do {
					case "driver": {
						_unit assignAsDriver _veh;
						_unit moveInDriver _veh;
					};
					case "cargo": {
						_unit assignAsCargoIndex [_veh, _cargoIndex];
						_unit moveInCargo [_veh, _cargoIndex];
					};
					case "gunner";
					case "commander";
					case "turret": {
						_unit assignAsTurret [_veh, _turretPath];
						_unit moveInTurret [_veh, _turretPath];
					};
					default {
						_unit moveInAny _veh;
					};
				};
			};
		} foreach _units;
		//Applies the vehicle lock setting, so has to run after the crew is seated
		{[_x] call A3E_fnc_onVehicleSpawn;} foreach _groupVehicles;
		_grp setvariable ["a3e_homeMarker",_homemarker];
		switch(_taskstate) do {
			case "IDLE":
			{
				//Crews of static weapons and parked vehicles have no task. Keep them in place
			};
			case "GUARD";
			case "GARRISONED":
			{
				[_grp] call A3E_FNC_Guard;
			};
			case "PATROL":
			{
				[_grp] call A3E_FNC_Patrol;
			};
			case "SAD":
			{
				[_grp] call A3E_FNC_Patrol;
			};
			case "STROLL":
			{
				[_grp] call A3E_FNC_Stroll;
			};
			case "OCCUPY":
			{
				[_grp] call A3E_FNC_OCCUPY;
			};
			case "SHELTER":
			{
				[_grp] call A3E_FNC_SeekShelter;
			};
			default
			{
				[_grp] call A3E_FNC_Patrol;
			};
		};
		//Also adds the group to debug tracking
		if(_side == civilian) then {
			[_grp] call A3E_fnc_onCivilianGroupSpawn;
		} else {
			[_grp] call A3E_fnc_onEnemyGroupSpawn;
		};
		_groups pushBack _grp;
		["Group "+str(_grp)+" deserialized",["Zones","Spawning","Serialization"]] call a3e_fnc_log;
} foreach _serializedGroups;

_zone set ["groups",_groups];
_zone set ["serializedgroups",[]];