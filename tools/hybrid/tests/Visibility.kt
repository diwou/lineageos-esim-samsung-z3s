fun main() {
    val internal = HybridState(1, mapOf(10 to 0,20 to 1),true)
    val tray = HybridState(2, mapOf(10 to 0,30 to 2),true)
    for (state in listOf(internal,tray)) {
        check(showZ3sProfile(true,false,10,state))
        check(showZ3sProfile(true,false,20,state) == (state.second==1))
        check(showZ3sProfile(true,false,30,state) == (state.second==2))
        check(showZ3sProfile(true,true,999,state))
        check(!showZ3sProfile(true,false,999,state))
        check(showZ3sProfile(false,false,999,state))
        check(showZ3sProfile(true,false,-1,state))
        check(showZ3sProfile(true,false,999,state.copy(known=false)))
    }
    check(showZ3sProfile(true,false,999,null))
    var current: Int? = 1
    val next = { z3sDestination(current) }
    check(next() == 2)
    current = 2
    check(next() == 1)
    current = null
    check(next() == 0)
    current = 1
    check(next() == 2)
    println("17 profile and 4 destination checks OK")
}
