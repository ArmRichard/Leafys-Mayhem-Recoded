# Leafys Mayhem

## Warning this is very early on in devolopment expect bugs and logic problems
Please dont bring this into a sync you care about future updates are planned and they should break older versions

## requirements
1. a Legal copy of Borderlands 3 / Tiny Tina's Wonderlands (steam, epic, gog) all should work
2. the sdkmod loader for BL3/TTWL [BL3 mod database](https://bl-sdk.github.io/oak-mod-db/) yes it works with both

## how to setup
1. setup the sdkmod loader above
2. after you have the mod loader setup grab the [latest release](https://github.com/OnlyLeafeon/Leafys-Mayhem/releases)
3. unzip the mod into the sdk_mods folder (ensure that when you click into the mods folder it has the python files not another folder)

## how to connect (this will change)
1. enable the mod 
2. in the game console run ap_connect "address:port" "slotname"
3. enjoy and play
4. when your done playing or need to disconnect run ap_disconnect

## some debug commands incase something breaks
| command             | what it does                |
|---------------------|-----------------------------|
| ap_lock_rarity      | locks a rarity              |
| ap_lock_type        | locks a type of gun         |
| ap_rarities         | shows raritys locked status |
| ap_types            | shows types locked staus    |
| ap_unlock_rarity    | unlocks a rarity            |
| ap_unlock_type      | unlocks a gun type          |
| ap_lock_area        | locks an area               |
| ap_unlock_all_areas | unlocks all areas           |
| ap_unlock_area      | unlock an area              |
| ap_area_locks_off   | turns off area locks        |
| ap_area_locks_on    | turns on area locks         |