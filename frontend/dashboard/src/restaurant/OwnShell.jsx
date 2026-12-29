import Shell from "../components/Shell.jsx";
import { RESTAURANT_NAV } from "./nav.js";
import { useRestaurant } from "./useRestaurant.js";

/** For pages where the backend always answers with the signed-in restaurant's own data, whichever board is open. */
export default function OwnShell({ children }) {
  const { own, restaurant } = useRestaurant();
  return <Shell title={(own ?? restaurant)?.name ?? "Restaurant"} nav={RESTAURANT_NAV}>{children}</Shell>;
}
