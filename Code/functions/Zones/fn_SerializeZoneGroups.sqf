params["_zoneIndex"];

//["Starting serialization of zone "+str _zoneIndex,["Zones","Spawning","Serialization"]] call a3e_fnc_log;

private _zone = A3E_Zones select _zoneIndex;
private _marker = _zone get "marker";
private _groups = _zone get "groups";
private _serializedGroups = [];


{
	private _grp = _x;
	private _aliveUnits = [];
	if(!isNull _grp) then {
		_aliveUnits = (units _grp) select {alive _x};
	};
	//Wiped out groups are not saved, otherwise their dead would return with the zone
	if(count _aliveUnits > 0) then {
		private _vehicleList = [];
		private _groupVehicles = [];
		private _units  = [];
		{
			private _unit = createHashMap;
			_unit set ["_class",typeof _x];
			_unit set ["_pos",getposATL _x];
			_unit set ["_dir",getdir _x];
			_unit set ["_loadout",getUnitLoadout [_x,false]];
			_unit set ["_rank",rank _x];
			private _hdmg = getAllHitPointsDamage _x;
			if((count _hdmg) >=3) then {
				_unit set ["_dmg",getAllHitPointsDamage _x];
			} else {
				_unit set ["_dmg",getdammage _x];
			};
			if(vehicle _x != _x) then {
				private _in = _vehicleList find (vehicle _x);
				if(_in<0) then {
					_in = count _vehicleList;
					//Vehicle not yet serialized. Do it now!
					private _v = vehicle _x;
					private _veh = createHashMap;
					_veh set ["_class",typeof _v];
					_veh set ["_pos",getposATL _v];
					_veh set ["_dir",getdir _v];
					_veh set ["_fuel",fuel _v];
					private _hdmg = getAllHitPointsDamage _v;
					if((count _hdmg) >=3) then {
						_veh set ["_dmg",getAllHitPointsDamage _v];
					} else {
						_veh set ["_dmg",getdammage _v];
					};
					_vehicleList pushBack _v;
					_groupVehicles pushBack _veh;
				};

				_unit set ["_vehicleIndex",_in];
				//Use the seat really occupied. assignedVehicleRole is empty for units that were only moved in
				private _crewUnit = _x;
				private _seat = (fullCrew (vehicle _x)) select {(_x select 0) isEqualTo _crewUnit};
				if(count _seat > 0) then {
					(_seat select 0) params ["","_role","_cargoIndex","_turretPath"];
					_unit set ["_vehiclePosition",[toLower _role,_cargoIndex,_turretPath]];
				} else {
					_unit set ["_vehiclePosition",["",-1,[]]];
				};
			};
			_units pushBack _unit;
		} foreach _aliveUnits;
		private _ser = createHashMap;
		_ser set ["_homemarker",_marker];
		_ser set ["_units",_units];
		_ser set ["_vehicles",_groupVehicles];
		_ser set ["_side",side _x];
		_ser set ["_taskstate",[_x] call A3E_fnc_GetTaskState];
		_serializedGroups PushBack _ser;

		{
			deletevehicle _x;
		} foreach (units _grp);
		deletegroup _grp;
		{deletevehicle _x;} foreach _vehicleList;
		["Group serialized and deleted",["Zones","Spawning","Serialization"]] call a3e_fnc_log;
	};
} foreach _groups;

_zone set ["serializedgroups",_serializedGroups];
_zone set ["groups",[]];